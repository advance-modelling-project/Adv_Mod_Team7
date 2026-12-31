"""RFID dispatch and recovery priorities based on observable tags and orders."""
from collections import Counter, defaultdict

from Modularized_Code.config import CrateType, UnitLoad


def dirty_history_count(ul: UnitLoad) -> int:
    """Count positive product-history signals, including mixed loads."""
    return sum(1 for rti in ul.rtis if rti.product is not None and rti.product.makes_dirty)


def average_detention(ul: UnitLoad) -> float:
    return sum(rti.detention_time for rti in ul.rtis) / len(ul.rtis) if ul.rtis else 0.0


def select_for_dispatch(washed, unwashed, needs_washed, quantity):
    """Select whole loads without changing inventory or consulting condition flags."""
    if needs_washed is True:
        return sorted(washed, key=average_detention, reverse=True)[:quantity]

    # Flexible demand may use any unwashed stock. Keep washed stock as fallback.
    ranked = sorted(unwashed, key=lambda ul: (dirty_history_count(ul) > 0, -average_detention(ul)))
    if len(ranked) < quantity:
        ranked.extend(sorted(washed, key=average_detention, reverse=True))
    return ranked[:quantity]


def washed_deficits(orders, washed_stock, processing_buffer, horizon):
    """Net strict demand due by completion, in ULs, using only existing orders."""
    demand = Counter()
    for order in orders:
        if order.needs_washed is True and order.creation_step + order.lead_time <= horizon:
            demand[order.crate_type] += order.quantity
    processing = Counter(ul.crate_type for ul in processing_buffer)
    return {
        ct: max(0, demand[ct] - len(washed_stock[ct]) - processing[ct])
        for ct in CrateType
    }


def select_shortage_aware_uls(candidates, deficits, capacity):
    """Apply v3 diminishing priority, then product history and node detention."""
    by_type = defaultdict(list)
    seen = set()
    for ul in candidates:
        if ul.id in seen:
            continue
        seen.add(ul.id)
        priority = (dirty_history_count(ul), average_detention(ul))
        by_type[ul.crate_type].append((priority, ul))
    for loads in by_type.values():
        loads.sort(key=lambda item: item[0], reverse=True)

    remaining = Counter(deficits)
    allocated = Counter()
    selected = []
    while len(selected) < capacity and by_type:
        short = [ct for ct in by_type if remaining[ct] > 0]
        if short:
            ct = max(short, key=lambda c: (remaining[c] / (1 + allocated[c]), remaining[c], c.name))
            remaining[ct] -= 1
        else:
            ct = max(by_type, key=lambda c: (by_type[c][0][0], c.name))
        selected.append(by_type[ct].pop(0)[1])
        allocated[ct] += 1
        if not by_type[ct]:
            del by_type[ct]
    return selected
