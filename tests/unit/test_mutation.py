"""S3.1: changed-line mutants. Written ahead of the story."""

from tester_agent.quality import mutants_for_line


def test_mutants_flip_one_operator_each_and_keep_indentation():
    muts = mutants_for_line("src/a.py", 5, "    if amount > balance and ok:")
    assert [m.mutated for m in muts] == [
        "    if amount >= balance and ok:",
        "    if amount > balance or ok:",
    ]


def test_mutants_ignore_operators_inside_strings():
    assert mutants_for_line("src/a.py", 1, 'msg = "a > b"') == []
