from separation import Separation


def trial(axis, interruption=False, lift=False):
    s = Separation()
    for seq, d in enumerate([600, 530, 400, 350, 300, 0, 0, 0, 0, 320, 340, 355, 400]):
        points = [[0, 2, 1, 100, 100]]
        if d:
            points.append(
                [
                    1,
                    3,
                    1,
                    100 + (d if axis == "X" else 0),
                    100 + (d if axis == "Y" else 0),
                ]
            )
        if seq == 7 and lift:
            points = []
        s.update(
            {
                "us": seq * 10000,
                "points": points,
                "error": None,
                "lost": seq == 7 and interruption,
            }
        )
    return s.summary()


for axis in ["X", "Y"]:
    assert trial(axis)[axis] == {"n": 1, "median": 34.2, "last": 34.2}
    assert trial(axis, lift=True)[axis]["n"] == 0
    assert trial(axis, interruption=True)[axis]["n"] == 0
print("Axis checks passed for approach, spread, full lift and dropped sample")
