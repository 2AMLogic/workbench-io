"""Compare documented transient results at the precision of the ngspice sweeps."""
from decimal import Decimal


def assert_spice_table(test, proposal, heading, rows):
    # Different ngspice versions can round adjoining samples differently.
    # Allow one printed digit for time (1–2 ns steps) and peak current only.
    # The simulations check electrical limits before any display rounding.
    tolerance = {"ns": Decimal("1"), "mA": Decimal("0.1")}
    test.assertEqual(proposal.count(heading), 1)
    table = proposal.split(heading)[1].split("\n\n", 1)[0].splitlines()[2:]
    test.assertEqual(len(rows), len(table), heading)
    for actual, expected in zip(rows, table):
        measured, printed = actual.split("|"), expected.split("|")
        test.assertEqual(len(measured), len(printed), actual)
        for value, reference in zip(measured, printed):
            number, _, unit = value.strip().partition(" ")
            if unit in tolerance:
                target, _, label = reference.strip().partition(" ")
                test.assertEqual(unit, label, expected)
                test.assertAlmostEqual(Decimal(number), Decimal(target), delta=tolerance[unit], msg=actual)
            else:
                test.assertEqual(value, reference, actual)
