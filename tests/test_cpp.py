"""Every verdict for C++, and attacks aimed at the compiler. Docker must be running."""

from pathlib import Path

import pytest

from judge import verdict as verdict_module
from judge.verdict import TestCase, Verdict, judge, load_tests, warm_up
from languages import LANGUAGES

SUM = Path(__file__).parent.parent / "problems" / "sum"


def judge_cpp(solution, tests=None):
    return judge(solution, tests or [TestCase("", "")], language=LANGUAGES["cpp"])


def program(body):
    return "#include <bits/stdc++.h>\nusing namespace std;\nint main() {\n" + body + "\n}\n"


@pytest.mark.parametrize(
    "body, verdict, failed_test",
    [
        ("long long a, b; cin >> a >> b; cout << a + b << endl;", Verdict.ACCEPTED, None),
        ("cout << 5;", Verdict.WRONG_ANSWER, 2),  # right for test 1 only
        ('throw runtime_error("no");', Verdict.RUNTIME_ERROR, 1),
        ("int* p = nullptr; *(volatile int*)p = 1;", Verdict.RUNTIME_ERROR, 1),
        ("for (volatile int i = 0;; i = i + 1);", Verdict.TIME_LIMIT, 1),
        ("while (true) memset(new char[1 << 20], 1, 1 << 20);", Verdict.MEMORY_LIMIT, 1),
        ('while (true) cout << "spam spam spam";', Verdict.OUTPUT_LIMIT, 1),
        ("cout << a + b", Verdict.COMPILATION_ERROR, None),
    ],
    ids=["correct", "wrong", "exception", "bad-pointer", "loop", "memory", "output", "typo"],
)
def test_verdict(solution_file, body, verdict, failed_test):
    result = judge_cpp(solution_file(program(body)), load_tests(SUM))
    assert (result.verdict, result.failed_test) == (verdict, failed_test), result.detail


def test_compiler_message_points_at_the_mistake(solution_file):
    detail = judge_cpp(solution_file("int main() {\n    retrun 0;\n}\n")).detail
    assert "main.cpp:2:5: error" in detail
    assert "/sandbox" not in detail


@pytest.mark.parametrize(
    "code",
    [
        # Templates that need endless work from the compiler.
        ("template<int N, int M> struct S { static constexpr long v ="
         " S<N - 1, M>::v + S<N - 1, M + (1 << N)>::v; };\n"
         "template<int M> struct S<0, M> { static constexpr long v = 1; };\n"
         "int main() { return S<28, 0>::v; }"),
        '#include "/dev/zero"\nint main() {}',  # an endless file
        "int big[100'000'000] = {1};\nint main() {}",  # a 400 MB program
    ],
    ids=["slow", "endless-include", "huge-program"],
)
def test_compiler_bombs_are_contained(solution_file, code):
    assert judge_cpp(solution_file(code)).verdict == Verdict.COMPILATION_ERROR


def test_warm_up_works_for_every_language(no_containers_left_behind, monkeypatch):
    problems = []
    monkeypatch.setattr(verdict_module.logger, "error", lambda *args: problems.append(args))
    warm_up()
    assert problems == []
