"""Calculate time savings from observed durations supplied by the operator."""
import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual-minutes", type=float, required=True)
    parser.add_argument("--assisted-minutes", type=float, required=True)
    args = parser.parse_args()
    if args.manual_minutes <= 0 or args.assisted_minutes < 0:
        parser.error("Manual time must be positive and assisted time must be nonnegative")
    reduction = 100 * (args.manual_minutes - args.assisted_minutes) / args.manual_minutes
    print(f"Time reduction for the supplied observations: {reduction:.1f}%")


if __name__ == "__main__":
    main()
