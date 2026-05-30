from backend.aggregator import choose_winner, disagreement_level, vote_distribution, weighted_distribution


def test_vote_distribution_and_winner():
    options = ["2027-2029", "2030-2035", "2035-2040"]
    votes = ["2030-2035", "2030-2035", "2027-2029"]
    distribution = vote_distribution(options, votes)
    assert distribution == {"2027-2029": 1, "2030-2035": 2, "2035-2040": 0}
    assert choose_winner(distribution) == "2030-2035"


def test_tie_has_no_single_winner():
    assert choose_winner({"A": 2, "B": 2}) is None


def test_weighted_distribution():
    options = ["A", "B"]
    weighted = weighted_distribution(options, [("A", 0.5), ("A", 0.25), ("B", 0.9)])
    assert weighted == {"A": 0.75, "B": 0.9}
    assert choose_winner(weighted) == "B"


def test_disagreement_level():
    assert disagreement_level({"A": 10, "B": 0, "C": 0}) == "low"
    assert disagreement_level({"A": 4, "B": 3, "C": 3}) == "high"
