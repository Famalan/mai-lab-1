import asyncio
from unittest import IsolatedAsyncioTestCase

from labschool.jobs import AnalysisJob, QueueFull, Runner, SlowAdapter


def job() -> AnalysisJob:
    return AnalysisJob("s", "hash", "length", "config", "key", "1")


class Jobs(IsolatedAsyncioTestCase):
    async def test_limit(self) -> None:
        gate = asyncio.Event()
        op = SlowAdapter(gate)
        runner = Runner(op, 3, 20)
        jobs = [job() for _ in range(20)]
        for j in jobs:
            runner.submit(j)
        with self.assertRaises(QueueFull):
            runner.submit(job())
        runner.cancel(jobs[19].job_id)
        task = asyncio.create_task(runner.run())
        for _ in range(3):
            await asyncio.wait_for(op.started.get(), 1)
        self.assertTrue(runner.cancel(jobs[0].job_id))
        await asyncio.wait_for(op.started.get(), 1)
        gate.set()
        await task
        await runner.close()
        self.assertEqual((op.peak, op.active), (3, 0))
        self.assertEqual(
            [j.status for j in jobs], ["cancelled"] + ["succeeded"] * 18 + ["cancelled"]
        )

    async def test_failure(self) -> None:
        for op, status in [
            (SlowAdapter(fail=True), "failed"),
            (SlowAdapter(asyncio.Event()), "timed_out"),
        ]:
            runner = Runner(op, timeout=0.02)
            j = job()
            runner.submit(j)
            await runner.run()
            self.assertEqual(j.status, status)
            self.assertFalse(op.active)

    async def test_shutdown(self) -> None:
        op = SlowAdapter(asyncio.Event())
        runner = Runner(op)
        runner.submit(job())
        task = asyncio.create_task(runner.run())
        await op.started.get()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(op.active or runner.active)

    async def test_persistence_failure_is_local(self) -> None:
        for phase in ("running", "succeeded"):
            first, second = job(), job()

            def store(j, result):
                if j is first and j.status == phase:
                    raise OSError()

            runner = Runner(SlowAdapter(), 1, notify=store)
            runner.submit(first)
            runner.submit(second)
            await runner.run()
            self.assertEqual(
                (first.status, first.error_code, second.status),
                ("failed", "storage_error", "succeeded"),
            )

    async def test_partial_pipe_timeout(self) -> None:
        from threading import Event
        from unittest.mock import MagicMock, patch

        from labschool.worker import compute

        ctx = MagicMock()
        read, write = MagicMock(), MagicMock()
        ctx.Pipe.return_value = read, write
        released = Event()
        process = ctx.Process.return_value
        process.kill.side_effect = released.set

        def delayed():
            released.wait(1)
            return "late"

        read.recv.side_effect = delayed
        with patch("labschool.worker.multiprocessing.get_context", return_value=ctx):
            with self.assertRaises(TimeoutError):
                async with asyncio.timeout(0.04):
                    await compute((), None, job())
        process.join.assert_called_once()
        process.close.assert_called_once()
