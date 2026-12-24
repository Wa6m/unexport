import shutil
import zipfile
from pathlib import Path

import pytest

from unexport.core import detect, extract, registry
from unexport.extractors.reddit import RedditExtractor

FIXTURE = Path(__file__).parent / "fixtures" / "reddit"
POSTS_HEADER = "id,permalink,date,ip,subreddit,gildings,title,url,body\n"
COMMENTS_HEADER = "id,permalink,date,ip,subreddit,gildings,link,parent,body,media\n"


def _by_id(path=FIXTURE):
    return {item.item_id: item for item in RedditExtractor.extract(path)}


def test_detected():
    assert RedditExtractor.detect(FIXTURE)
    assert "reddit" in registry()
    assert [d.extractor.name for d in detect(FIXTURE)] == ["reddit"]


@pytest.mark.parametrize(
    "name, text",
    [
        ("posts.csv", "id,title,body,date\n1,Hello,World,2024-01-01\n"),
        ("comments.csv", "Comment ID,Channel ID,Comment Text\n1,2,Hello\n"),
        ("comments.csv", ""),
        # Reddit's columns under a name we do not read
        ("comment_headers.csv", COMMENTS_HEADER),
    ],
)
def test_other_csvs_not_detected(tmp_path, name, text):
    (tmp_path / name).write_text(text, encoding="utf-8")
    assert not RedditExtractor.detect(tmp_path)
    assert not RedditExtractor.detect(tmp_path / name)
    assert list(RedditExtractor.extract(tmp_path)) == []


def test_text_post():
    post = _by_id()["fakep1"]
    assert (post.source, post.kind) == ("reddit", "post")
    assert post.title == "First tomatoes, finally"
    assert post.body.startswith('They took "only" three months.\n\n- two red ones\n- one green one')
    assert "**Link:**" not in post.body  # its url is its own permalink
    assert post.created_at == "2024-05-04T09:15:00+00:00"
    assert post.metadata["subreddit"] == "examplegardens"
    assert post.metadata["gildings"] == 1


def test_link_and_removed_posts():
    items = _by_id()
    assert "<https://example.com/watering>" in items["fakep2"].body
    assert items["fakep2"].metadata["url"] == "https://example.com/watering"
    assert items["fakep3"].title == "What eats basil at night?"
    assert "[removed]" not in items["fakep3"].body
    assert items["fakep3"].body.strip()


def test_comment():
    items = _by_id()
    comment = items["fakec1"]
    assert comment.kind == "comment"
    assert comment.title == "Copper tape, mostly."
    assert comment.body.startswith("> How do you stop slugs?\n\nCopper tape, mostly.\nIt works, usually.")
    assert comment.created_at == "2024-05-07T18:45:10+00:00"
    assert comment.metadata["parent"] == "fakec0"
    assert "fakec2" not in items  # deleted, nothing left to keep


def test_ip_address_is_not_exported():
    for item in RedditExtractor.extract(FIXTURE):
        assert "192.0.2.10" not in f"{item.body}{item.metadata}"


@pytest.mark.parametrize("name, kind", [("posts.csv", "post"), ("comments.csv", "comment")])
def test_only_one_file(tmp_path, name, kind):
    shutil.copy(FIXTURE / name, tmp_path)
    assert RedditExtractor.detect(tmp_path)
    for path in (tmp_path, tmp_path / name):
        assert {i.kind for i in RedditExtractor.extract(path)} == {kind}


def test_zip_with_top_level_folder(tmp_path):
    archive = tmp_path / "export.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for file in FIXTURE.glob("*.csv"):
            zf.write(file, f"export_someone_20240509/{file.name}")
    assert len(list(extract(archive))) == 4


def test_messy_rows(tmp_path):
    (tmp_path / "posts.csv").write_text(
        POSTS_HEADER + "p1,/r/a/comments/p1/x/,not a date,,a,,Title only,,\np2,,,,a,0,[deleted by user],,[removed]\np3\n",
        encoding="utf-8",
    )
    (tmp_path / "comments.csv").write_bytes(
        (COMMENTS_HEADER + 'c1,,,,a,0,,,"one\r\ntwo",\r\nc2,,,,a,0,,,,https://example.com/pic.png\r\n').encode("utf-8-sig")
    )
    items = _by_id(tmp_path)
    assert list(items) == ["p1", "c1", "c2"]
    assert items["p1"].created_at is None
    assert items["p1"].metadata["permalink"] == "https://www.reddit.com/r/a/comments/p1/x/"
    assert items["c1"].body.startswith("one\ntwo\n")
    assert items["c2"].title == "Comment in r/a"
    assert "https://example.com/pic.png" in items["c2"].body
