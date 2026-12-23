"""Tests for the zerg unit graph: ownership overlap, waves and bad graphs."""

import pytest
from unit_graph import check_graph


@pytest.mark.parametrize(
    ("first", "second", "overlap", "second_kind"),
    [
        (["src/a.py"], ["src/a.py"], True, "code"),
        (["src/a/"], ["src/a/x.py"], True, "code"),
        (["Src/A.py"], ["src/a.py"], True, "code"),
        (["src/a/"], ["src/a/b/"], True, "code"),
        (["src/ab.py"], ["src/a.py"], False, "code"),
        (["src/a/"], ["src/ab/x.py"], False, "code"),
        (["a.py"], ["a.py"], True, "integration"),
    ],
)
def test_overlapping_owns_are_rejected(make_unit, make_graph, first, second, overlap, second_kind):
    units = [make_unit("u1", first), make_unit("u2", second, kind=second_kind)]
    if second_kind == "code":
        units.append(make_unit("integ", kind="integration"))
    problems = check_graph(make_graph(*units)).problems
    assert bool(problems) == overlap
    if overlap:
        assert any("u1" in p and "u2" in p for p in problems)


def test_waves_follow_the_dependency_graph(make_unit, make_graph):
    graph = make_graph(
        make_unit("u1"),
        make_unit("u2", deps=["u1"]),
        make_unit("u3", deps=["u1"]),
        make_unit("u4", deps=["u2", "u3"]),
        make_unit("u5"),
        make_unit("integrate", deps=["u1"], kind="integration"),
    )
    result = check_graph(graph)
    assert result.problems == []
    assert result.waves == [["u1", "u5"], ["u2", "u3"], ["u4"], ["integrate"]]


def _bad_cycle(u, g):
    return g(u("a", deps=["b"]), u("b", deps=["a"]), u("i", kind="integration"))


@pytest.mark.parametrize(
    "build",
    [
        _bad_cycle,
        lambda u, g: g(u("a", deps=["zz"]), u("i", kind="integration")),
        lambda u, g: g(u("a", deps=["a"]), u("i", kind="integration")),
        lambda u, g: g(u("a", deps=["i"]), u("i", kind="integration")),
        lambda u, g: g(u("a")),
        lambda u, g: g(u("a", kind="integration"), u("i", kind="integration")),
        lambda u, g: g(u("a", ["x.py"], model="haiku"), u("i", kind="integration")),
        lambda u, g: g(u("a", model="opus"), u("i", kind="integration")),
        *[
            (lambda path: lambda u, g: g(u("a", [path]), u("i", kind="integration")))(bad)
            for bad in ("../x.py", "/etc/x", "C:/x.py", "src/*.py", "src/./a.py")
        ],
    ],
)
def test_bad_graphs_are_rejected(make_unit, make_graph, build):
    result = check_graph(build(make_unit, make_graph))
    assert result.problems
    assert result.waves == []
