# Legacy Trading Bot

A modular Python trading bot developed as a personal project to explore automated trading, market analysis, and software architecture.

The project integrates with the Binance API, supports paper trading, and includes automated tests and CI workflows. It was built as an experimental platform for evaluating trading hypotheses and developing automated order management logic such as OCO and trailing stop strategies.

> **Note:** This project was developed for educational and experimental purposes. It is not intended for production use or financial advice.

---

## Features

- Modular architecture with separated core, adapters, runtime, and configuration layers
- Binance API integration (live and testnet)
- Paper trading and mock backends
- Automated order management
- OCO (One-Cancels-the-Other) and trailing stop logic
- Interactive console launcher
- Automated tests using pytest
- Continuous Integration with GitHub Actions
- Environment-based configuration using `.env` files

---

## Technologies Used

- Python
- Binance API
- Pytest
- GitHub Actions
- Google Cloud (experimental deployment work)
- Matplotlib (planned visualization)
- Pandas and NumPy (planned data analysis and backtesting)

---

## Project Structure

```text
alpha_bot/
├── core/        # Trading logic (OCO, trailing stop)
├── adapters/    # Binance, mock, and paper backends
├── runtime/     # Legacy bridge and execution loops
├── cfg/         # Environment validation and configuration

scripts/         # Utilities and smoke tests
tests/           # Automated test suite
.github/         # CI workflows
```

---

## Quick Start

### Clone the repository

```bash
git clone https://github.com/Siddhartha-92/legacy-trading-bot.git
cd legacy-trading-bot
```

### Create and activate a virtual environment

```bash
python -m venv venv
```

Windows:

```bash
venv\Scripts\activate
```

Linux/macOS:

```bash
source venv/bin/activate
```

### Install dependencies

```bash
pip install -r requirements.txt
```

### Run the launcher

```bash
python launch.py
```

Select the `MOCK` backend to start in a safe paper-trading environment.

---

## Example Capabilities

- Monitor market prices
- Simulate wallet balances
- Create and manage buy orders
- Configure OCO and trailing stop logic
- Run diagnostics and smoke tests
- Experiment with trading strategies

---

## Learning Objectives

This project was developed to practice:

- Python programming
- API integration
- Software architecture and modular design
- Automated testing
- Continuous Integration
- State management
- Trading automation
- Quantitative experimentation and KPI-based evaluation

---

## Future Enhancements

- Historical backtesting engine
- KPI dashboard
- Volume-based indicators inspired by the Konkorde methodology
- Market visualization with Matplotlib
- Telegram-based remote control
- Cloud deployment automation

---

## What I Learned

Building this project required solving problems related to:

- Secure handling of API credentials
- Designing maintainable software
- Simulating trading environments
- Debugging asynchronous systems
- Writing automated tests
- Structuring a project for public release

This repository reflects a substantial self-directed learning effort and an end-to-end software development process.

---

## License

This project is provided for educational purposes.
