"""Days a UK shop knows in advance it may be closed."""
import pandas as pd

# England and Wales bank holidays covering the dataset.
BANK_HOLIDAYS = pd.to_datetime([
    "2009-12-25", "2009-12-28",
    "2010-01-01", "2010-04-02", "2010-04-05", "2010-05-03", "2010-05-31", "2010-08-30",
    "2010-12-27", "2010-12-28",
    "2011-01-03", "2011-04-22", "2011-04-25", "2011-04-29", "2011-05-02", "2011-05-30",
    "2011-08-29", "2011-12-26", "2011-12-27",
])

# Not bank holidays, but the shop is closed on them too.
EASTER_SUNDAYS = pd.to_datetime(["2010-04-04", "2011-04-24"])


def expected_closed(index: pd.DatetimeIndex):
    """Bank holidays, Easter Sunday and the Christmas break (24 December to 1 January)."""
    christmas = ((index.month == 12) & (index.day >= 24)) | ((index.month == 1) & (index.day == 1))
    return index.isin(BANK_HOLIDAYS) | index.isin(EASTER_SUNDAYS) | christmas
