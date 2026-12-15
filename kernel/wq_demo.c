// SPDX-License-Identifier: GPL-2.0
#define pr_fmt(fmt) KBUILD_MODNAME ": " fmt

#include <linux/delay.h>
#include <linux/errno.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/workqueue.h>

#define DEMO_MAX_JOBS 10
#define DEMO_FAST_MS 20
#define DEMO_SLOW_MS 250

struct wq_demo_job {
	struct work_struct work;
	unsigned int delay_ms;
};

static struct wq_demo_job demo_jobs[DEMO_MAX_JOBS];

static unsigned int jobs = DEMO_MAX_JOBS;
module_param(jobs, uint, 0444);
MODULE_PARM_DESC(jobs, "Number of work items (1-10)");

static unsigned int slow_pos = 1;
module_param(slow_pos, uint, 0444);
MODULE_PARM_DESC(slow_pos, "Slow work item's 1-based queue position");

static void wq_demo_run(struct work_struct *work)
{
	struct wq_demo_job *job = container_of(work, struct wq_demo_job, work);

	msleep(job->delay_ms);
}

static int __init wq_demo_init(void)
{
	struct workqueue_struct *queue;
	unsigned int index;

	if (!jobs || jobs > DEMO_MAX_JOBS || !slow_pos || slow_pos > jobs) {
		pr_err("expected 1 <= slow_pos <= jobs <= %d\n", DEMO_MAX_JOBS);
		return -EINVAL;
	}

	queue = alloc_ordered_workqueue("wqscope_demo", 0);
	if (!queue)
		return -ENOMEM;

	pr_info("submitting jobs=%u slow_pos=%u fast_ms=%d slow_ms=%d\n",
		jobs, slow_pos, DEMO_FAST_MS, DEMO_SLOW_MS);
	for (index = 0; index < jobs; index++) {
		struct wq_demo_job *job = &demo_jobs[index];

		job->delay_ms = index + 1 == slow_pos ? DEMO_SLOW_MS : DEMO_FAST_MS;
		INIT_WORK(&job->work, wq_demo_run);
		queue_work(queue, &job->work);
	}

	/* Wait for all callbacks before reporting that the batch has finished. */
	destroy_workqueue(queue);
	pr_info("completed jobs=%u slow_pos=%u\n", jobs, slow_pos);
	return 0;
}

static void __exit wq_demo_exit(void)
{
	/* The queue and its callbacks were drained during module initialization. */
}

module_init(wq_demo_init);
module_exit(wq_demo_exit);

MODULE_DESCRIPTION("Ordered workqueue workload for WQScope latency tracing");
MODULE_LICENSE("GPL");
