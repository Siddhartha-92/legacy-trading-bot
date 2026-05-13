from alpha_bot.cfg.env import load_config
load_config()

from alpha_bot.adapters import backend as be

acct = be.get_account()
print("Balances en Testnet:")
for b in acct["balances"]:
    if float(b["free"]) > 0 or float(b["locked"]) > 0:
        print(b)
