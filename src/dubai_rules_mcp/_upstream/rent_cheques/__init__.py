"""dubai-rent-cheques: the arithmetic of paying Dubai rent by cheque.

Source: Taza (https://taza.ae), dubai-rent-cheques
"""

from .words import (AmountError, MAX_FILS, format_aed, number_ar, number_en, to_fils,
                    words_ar, words_en)
from .schedule import (UAE_WEEKEND, ScheduleError, add_months, schedule, split_amount,
                       to_csv, to_ics)

__version__ = "1.0.1"

__all__ = ["AmountError", "MAX_FILS", "ScheduleError", "UAE_WEEKEND", "add_months",
           "format_aed", "number_ar", "number_en", "schedule", "split_amount", "to_csv",
           "to_fils", "to_ics", "words_ar", "words_en"]
