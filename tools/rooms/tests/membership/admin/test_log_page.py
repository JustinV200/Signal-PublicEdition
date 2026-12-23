"""The log page: its counts cover the whole log, even what a short page leaves out."""

from collections import Counter

from signal_rooms.membership.admin import change_setting, log_page, sign_entry


def test_counts_show_what_a_short_page_left_out(make_cluster, deps):
    cluster = make_cluster("ab")
    cluster.settle()
    owner, member, room = deps(cluster, "a"), deps(cluster, "b"), cluster.room_id
    for name in ("One", "Two", "Three"):
        change_setting(owner, room, "name", name)
    cluster.settle()
    forged = {"member": cluster["b"].signer.pub}
    sign_entry(member, room, "promote", forged, precheck=False)

    short = log_page(member, room, limit=2)
    assert [row["state"] for row in short["rows"]] == ["placed", "placed"]
    assert short["counts"]["dropped"] == 1
    whole = log_page(member, room, limit=500)
    tally = Counter(row["state"] for row in whole["rows"])
    assert whole["counts"] == {state: tally[state] for state in ("placed", "dropped", "waiting")}
    assert whole["counts"] == short["counts"]
    assert log_page(member, room, limit=2, offset=1)["rows"] == whole["rows"][1:3]
