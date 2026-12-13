from ytbulk.models import PENDING, UPLOADING, QueueItem, load_queue, save_queue


def test_defaults():
    item = QueueItem("/v/My <Trip>.mp4")
    assert (item.title, item.visibility, item.playlist_id) == ("My Trip", "private", "")


def test_interrupted_upload_is_requeued(tmp_path):
    save_queue([QueueItem("/v/a.mp4", status=UPLOADING)], tmp_path / "q.json")
    assert load_queue(tmp_path / "q.json")[0].status == PENDING
