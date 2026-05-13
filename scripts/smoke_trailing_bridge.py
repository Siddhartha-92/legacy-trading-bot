from alpha_bot.runtime.legacy_bridge import trailing_init, trailing_step


def main():
    side, entry, trail_pct = "long", 100.0, 0.05  # 5%
    st = trailing_init(side, entry, trail_pct)

    prices = [101, 105, 110, 109, 108, 107, 106, 105.4, 104.4]
    print("price\tstop")
    for px in prices:
        st, trig = trailing_step(px, st)
        print(f"{px:.2f}\t{st['stop_price']:.2f}")
        if trig:
            print(f"TRAIL HIT @ {px:.2f} (stop={st['stop_price']:.2f})")
            break

if __name__ == "__main__":
    main()
