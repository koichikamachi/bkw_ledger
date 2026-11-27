"""② 家賃（空室率を引いた毎月の額。1円未満切捨て）。"""

from fractions import Fraction


def monthly_collected(rent: int, vacancy: Fraction) -> int:
    return int(rent * (1 - Fraction(vacancy)))
