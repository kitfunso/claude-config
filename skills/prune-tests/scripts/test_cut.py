"""Self-check for cut.py: run `python -m pytest test_cut.py` in scripts/."""
from cut import _drop_cases, _drop_tests, _unused_helpers

TABLE = (b"import pytest\n\n\n@pytest.mark.parametrize('a,b', [\n    (1, 2),\n    (3, 4),\n    (5, 6),\n],"
         b" ids=['x', 'y', 'z'])\ndef test_t(a, b):\n    assert a < b\n")
CASES = {"t.py::test_t[x]": {"a": 0, "b": 0}, "t.py::test_t[y]": {"a": 1, "b": 1}, "t.py::test_t[z]": {"a": 2, "b": 2}}


def test_cut_rows_go_with_their_ids_and_the_rest_stays(tmp_path):
    f = tmp_path / "t.py"
    f.write_bytes(TABLE)
    gone = _drop_cases(f, ("test_t",), CASES, {"t.py::test_t[y]", "t.py::test_t[z]"})
    assert gone == {"t.py::test_t[y]", "t.py::test_t[z]"}
    out = f.read_text()
    assert "(1, 2)" in out and "(3, 4)" not in out and "(5, 6)" not in out
    assert "ids=['x']" in out


COMMENTED = (b"import pytest\r\n\r\n\r\n@pytest.mark.parametrize('n', [\r\n    # the base row\r\n    1,  # one\r\n"
             b"    # a later row\r\n    2,  # two\r\n    3])  # three\r\ndef test_c(n):\r\n    assert n\r\n")
C_CASES = {f"c.py::test_c[{i + 1}]": {"n": i} for i in range(3)}


def test_rows_on_their_own_lines_go_with_their_comments(tmp_path):
    f = tmp_path / "c.py"
    f.write_bytes(COMMENTED)
    _drop_cases(f, ("test_c",), C_CASES, {"c.py::test_c[2]", "c.py::test_c[3]"})
    assert f.read_bytes() == (b"import pytest\r\n\r\n\r\n@pytest.mark.parametrize('n', [\r\n    # the base row\r\n"
                              b"    1,  # one\r\n])\r\ndef test_c(n):\r\n    assert n\r\n")
    f.write_bytes(COMMENTED)
    _drop_cases(f, ("test_c",), C_CASES, {"c.py::test_c[1]"})
    assert b"base row" not in f.read_bytes() and b"    # a later row\r\n    2,  # two\r\n" in f.read_bytes()


def test_a_commented_last_row_above_its_own_bracket_line_goes_whole(tmp_path):
    f = tmp_path / "c.py"
    f.write_bytes(COMMENTED.replace(b"    3])  # three", b"    3,  # three\r\n])"))
    _drop_cases(f, ("test_c",), C_CASES, {"c.py::test_c[3]"})
    assert b"    2,  # two\r\n])\r\ndef" in f.read_bytes()


def test_a_table_whose_rows_do_not_match_the_cases_stays_whole(tmp_path):
    f = tmp_path / "t.py"
    f.write_bytes(TABLE)
    assert _drop_cases(f, ("test_t",), {k: v for k, v in CASES.items() if "z" not in k}, {"t.py::test_t[y]"}) == set()
    assert f.read_bytes() == TABLE

SRC = (b"import pytest\r\n\r\n\r\ndef _only_for_a(x):\r\n    return x\r\n\r\n\r\n"
       b"@pytest.mark.parametrize('v', [1, 2])\r\ndef test_a(v):\r\n    assert _only_for_a(v)\r\n\r\n\r\n"
       b"def test_b():\r\n    assert True\r\n\r\n\r\nclass TestC:\r\n    def test_c(self):\r\n        pass\r\n")


def test_a_cut_function_goes_with_its_decorator_and_crlf_stays(tmp_path):
    f = tmp_path / "test_x.py"
    f.write_bytes(SRC)
    _drop_tests(f, {("test_a",), ("TestC", "test_c")})
    out = f.read_bytes()
    assert b"test_a" not in out and b"parametrize" not in out and b"TestC" not in out
    assert b"def test_b():\r\n" in out and b"\n\n\n\n" not in out.replace(b"\r", b"")


def test_a_helper_left_unused_by_the_cut_is_found(tmp_path):
    f = tmp_path / "test_x.py"
    f.write_bytes(SRC)
    assert _unused_helpers(SRC.decode(), "") == {}
    _drop_tests(f, {("test_a",)})
    assert list(_unused_helpers(f.read_text(), "")) == ["_only_for_a"]
    assert _unused_helpers(f.read_text(), "from test_x import _only_for_a") == {}
