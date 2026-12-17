"""Offline position-control example with synthetic closing prices."""
import argparse
from statistics import mean


def propose(closes, held, pending):
    if len(closes) != 5:
        return "PAUSE: incomplete history"
    if pending:
        return "WAIT: reconcile pending order"
    target = int(closes[-1] > mean(closes))
    gap = target - held
    return {1: "BUY 1", 0: "NO ORDER", -1: "SELL 1"}[gap]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--held", type=int, choices=[0, 1], default=0)
    parser.add_argument("--pending", action="store_true")
    parser.add_argument("--missing", action="store_true")
    parser.add_argument("--last", type=int, default=105)
    args = parser.parse_args()
    closes = [98, 100, 102, 100, args.last]
    if args.missing:
        closes.pop()
    print("Offline example | Synthetic closes", closes)
    if len(closes) == 5:
        print("Mean", mean(closes), "| Held", args.held)
    print("Proposal only:", propose(closes, args.held, args.pending))


if __name__ == "__main__":
    main()
