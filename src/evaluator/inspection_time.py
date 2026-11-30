"""Elapsed time preserves the precision supplied by the inspection headers."""
from datetime import date
from decimal import Decimal
import re


def elapsed_days(previous, current, year_days):
    previous_month = bool(re.fullmatch(r'\d{4}-\d{2}',previous or ''))
    current_month = bool(re.fullmatch(r'\d{4}-\d{2}',current or ''))
    if previous_month != current_month:
        raise ValueError('Inspection dates have mixed precision. Confirm the exact date for the month-only campaign.')
    if previous_month and current_month:
        date.fromisoformat(previous+'-01')
        date.fromisoformat(current+'-01')
        a,b=previous.split('-'),current.split('-')
        months=(int(b[0])-int(a[0]))*12+int(b[1])-int(a[1])
        return Decimal(months)*Decimal(str(year_days))/12
    return (date.fromisoformat(current)-date.fromisoformat(previous)).days
