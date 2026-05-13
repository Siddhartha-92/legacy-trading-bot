# scripts/paper_console.py
# Consola de pruebas 100% en papel: no toca Binance.
from alpha_bot.adapters.broker_paper import Order, PaperBroker
from alpha_bot.runtime.legacy_bridge import trailing_init, trailing_step
from order_manager import make_oco

HELP = """
Comandos:
  help                           → esta ayuda
  status                         → estado (órdenes activas locales / fills / trailing)
  orders                         → lista de órdenes activas (registro local)
  fills                          → fills ejecutados
  buy <qty> <entry> <tp> <sl>    → crea OCO long en papel
  short <qty> <entry> <tp> <sl>  → crea OCO short en papel
  trail <long|short> <entry> <pct> → inicia trailing (pct en %)
  tick <px>                      → avanza mercado a ese precio (ejecuta órdenes y trailing)
  reset                          → reinicia estado
  exit                           → salir
"""

class Shell:
    def __init__(self):
        self.broker = PaperBroker()
        self.trail_state = None
        # Registro local de órdenes activas (lo mantenemos nosotros)
        self.active = {}  # id -> Order

    # ---- helpers ----
    def _reap_fills(self):
        """Elimina de 'active' las órdenes que ya se ejecutaron."""
        for f in self.broker.fills():
            self.active.pop(f.order_id, None)

    # ---- comandos ----
    def do_status(self):
        self._reap_fills()
        n_active = len(self.active)
        n_fills = len(list(self.broker.fills()))
        print(f"Órdenes activas: {n_active} | Fills: {n_fills}")
        if self.trail_state:
            print(f"Trailing: side={self.trail_state['side']} "
                  f"stop={self.trail_state['stop_price']:.4f}")

    def do_orders(self):
        self._reap_fills()
        if not self.active:
            print("(sin órdenes activas)")
            return
        for o in self.active.values():
            fields = [f"id={o.id}", f"side={o.side}", f"type={o.type}", f"qty={o.qty}"]
            if o.price is not None:      fields.append(f"price={o.price}")
            if o.stop_price is not None: fields.append(f"stop={o.stop_price}")
            print(" • " + " ".join(fields))

    def do_fills(self):
        fs = list(self.broker.fills())
        if not fs:
            print("(sin fills)")
            return
        for f in fs:
            print(f" • {f.order_id} @ {f.price}")

    def place_oco(self, side: str, qty: float, entry: float, tp: float, sl: float):
        oco = make_oco(side, qty, entry, tp, sl)
        tp_o, sl_o = oco["tp"], oco["sl"]

        o1 = Order(
            id=tp_o["client_order_id"], side=tp_o["side"],
            type=tp_o["type"], qty=tp_o["qty"], price=tp_o["price"]
        )
        o2 = Order(
            id=sl_o["client_order_id"], side=sl_o["side"],
            type=sl_o["type"], qty=sl_o["qty"], stop_price=sl_o["stop_price"]
        )
        self.broker.place(o1)
        self.broker.place(o2)
        # Guardamos en el registro local
        self.active[o1.id] = o1
        self.active[o2.id] = o2
        print("OCO colocada en papel.")

    def do_buy(self, args):
        if len(args) != 4:
            print("Uso: buy <qty> <entry> <tp> <sl>")
            return
        qty, entry, tp, sl = map(float, args)
        self.place_oco("long", qty, entry, tp, sl)

    def do_short(self, args):
        if len(args) != 4:
            print("Uso: short <qty> <entry> <tp> <sl>")
            return
        qty, entry, tp, sl = map(float, args)
        self.place_oco("short", qty, entry, tp, sl)

    def do_trail(self, args):
        if len(args) != 3:
            print("Uso: trail <long|short> <entry> <pct>")
            return
        side = args[0]
        entry = float(args[1])
        pct = float(args[2]) / 100.0
        self.trail_state = trailing_init(side, entry, pct)
        print(f"Trailing iniciado: side={side} entry={entry:.4f} "
              f"pct={pct*100:.2f}% stop={self.trail_state['stop_price']:.4f}")

    def do_tick(self, args):
        if len(args) != 1:
            print("Uso: tick <px>")
            return
        px = float(args[0])
        # 1) Ejecuta matching de órdenes en papel
        self.broker.tick(px)
        # 2) Trailing si está activo
        if self.trail_state:
            self.trail_state, trig = trailing_step(px, self.trail_state)
            if trig:
                print(f"TRAIL HIT @ {px:.4f} (stop={self.trail_state['stop_price']:.4f})")
        # 3) Actualiza registro local según fills
        self._reap_fills()
        # 4) Salida
        if self.trail_state:
            print(f"tick px={px:.4f} stop={self.trail_state['stop_price']:.4f}")
        else:
            print(f"tick px={px:.4f}")
        fs = [(f.order_id, f.price) for f in self.broker.fills()]
        if fs:
            print("fills:", fs)

    def do_reset(self):
        self.__init__()
        print("Estado reiniciado.")

def main():
    sh = Shell()
    print("Paper console — sin Binance.")
    print(HELP.strip())
    while True:
        try:
            raw = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue
        cmd, *args = raw.split()
        cmd = cmd.lower()
        if cmd in ("help", "?"):
            print(HELP.strip())
        elif cmd == "status":
            sh.do_status()
        elif cmd == "orders":
            sh.do_orders()
        elif cmd == "fills":
            sh.do_fills()
        elif cmd == "buy":
            sh.do_buy(args)
        elif cmd == "short":
            sh.do_short(args)
        elif cmd == "trail":
            sh.do_trail(args)
        elif cmd == "tick":
            sh.do_tick(args)
        elif cmd in ("reset",):
            sh.do_reset()
        elif cmd in ("exit", "quit"):
            break
        else:
            print("Comando desconocido. Escribí 'help'.")
    print("Bye!")

if __name__ == "__main__":
    main()
