# alpha_bot/runtime/legacy_bridge.py
from typing import Dict, Any, Tuple

def build_oco_from_prices(side: str, qty: float, entry: float, tp: float, sl: float) -> Dict[str, Dict[str, Any]]:
    if side not in ('long', 'short'):
        raise ValueError('side debe ser long o short')
    if side == 'long':
        assert tp > entry, 'TP debe estar sobre entry en long'
        assert sl < entry, 'SL debe estar bajo entry en long'
        return {
            'tp': {'type': 'LIMIT', 'side': 'SELL', 'qty': qty, 'price': tp},
            'sl': {'type': 'STOP_MARKET', 'side': 'SELL', 'qty': qty, 'stop_price': sl},
        }
    else:
        assert tp < entry, 'TP debe estar bajo entry en short'
        assert sl > entry, 'SL debe estar sobre entry en short'
        return {
            'tp': {'type': 'LIMIT', 'side': 'BUY', 'qty': qty, 'price': tp},
            'sl': {'type': 'STOP_MARKET', 'side': 'BUY', 'qty': qty, 'stop_price': sl},
        }

def trailing_init(side: str, entry_price: float, trail_pct: float) -> Dict[str, Any]:
    pct = trail_pct / 100.0
    stop = entry_price * (1 - pct) if side == 'long' else entry_price * (1 + pct)
    return {
        'side': side,
        'entry_price': entry_price,
        'trail_pct': trail_pct,  # porcentaje (ej 1.0 = 1%)
        'high_watermark': entry_price,
        'stop_price': stop
    }

def trailing_step(price: float, state: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
    side = state['side']
    pct  = (state.get('trail_pct') or 0.0) / 100.0
    high = state.get('high_watermark', state['entry_price'])
    stop = state.get('stop_price', state['entry_price'])

    if side == 'long':
        if price > high:
            high = price
            stop = high * (1 - pct)
        triggered = price <= stop
    else:
        if price < high:
            high = price
            stop = high * (1 + pct)
        triggered = price >= stop

    state.update({'high_watermark': high, 'stop_price': stop})
    return state, triggered
