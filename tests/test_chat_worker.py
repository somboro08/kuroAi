def test_chat_worker_entrypoint_is_importable():
    from app.workers.chat_worker import GROUP, RECLAIM_IDLE_MS, run_worker

    assert GROUP == "kuroai-chat-workers"
    assert RECLAIM_IDLE_MS >= 300_000
    assert callable(run_worker)
