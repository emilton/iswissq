#!/usr/bin/env python3
"""Plan print pixels or check effective PPI. Dimensions always mean final size.

No image manipulation, resampling, file inspection, or quality certification.
The check assumes the provided pixels fill the stated dimensions without crop.
"""

import argparse
import json
from decimal import Decimal, InvalidOperation, ROUND_CEILING


INCHES_PER_UNIT = {
    "in": Decimal(1),
    "ft": Decimal(12),
    "mm": Decimal(5) / Decimal(127),
    "cm": Decimal(50) / Decimal(127),
    "m": Decimal(5000) / Decimal(127),
}


def positive_decimal(value):
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("must be a finite positive number")
    if not number.is_finite() or number <= 0:
        raise argparse.ArgumentTypeError("must be a finite positive number")
    return number


def positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer")
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def calculate(width, height, unit, ppi, scale, pixel_width=None, pixel_height=None):
    # Divide by exact conversion factors for metric dimensions to avoid
    # rounding a value just above an integer before the ceiling operation.
    divisor = {"mm": Decimal("25.4"), "cm": Decimal("2.54"), "m": Decimal("0.0254")}
    if unit in divisor:
        inches_w, inches_h = width / divisor[unit], height / divisor[unit]
    else:
        inches_w, inches_h = width * INCHES_PER_UNIT[unit], height * INCHES_PER_UNIT[unit]
    required_w = int((inches_w * ppi).to_integral_value(rounding=ROUND_CEILING))
    required_h = int((inches_h * ppi).to_integral_value(rounding=ROUND_CEILING))
    result = {
        "final_size": {"width": float(width), "height": float(height), "unit": unit},
        "final_inches": {"width": float(inches_w), "height": float(inches_h)},
        "target_final_ppi": float(ppi),
        "required_pixels": {"width": required_w, "height": required_h},
        "artwork_scale_denominator": float(scale),
        "artwork_size": {"width": float(width / scale), "height": float(height / scale), "unit": unit},
        "target_artwork_ppi": float(ppi * scale),
        "rip_enlargement_percent": float(100 * scale),
    }
    if pixel_width is not None:
        effective_w = Decimal(pixel_width) / inches_w
        effective_h = Decimal(pixel_height) / inches_h
        # Compare pixel integers, avoiding floating-point threshold error.
        result["image_check"] = {
            "pixel_width": pixel_width,
            "pixel_height": pixel_height,
            "effective_final_ppi_width": float(effective_w),
            "effective_final_ppi_height": float(effective_h),
            "meets_requested_ppi": pixel_width >= required_w and pixel_height >= required_h,
            "aspect_ratio_matches_within_0_1_percent": abs(float(Decimal(pixel_width) / Decimal(pixel_height) / (inches_w / inches_h) - 1)) <= 0.001,
            "assumption": "Pixels fill the final dimensions without cropping; inspect crop and distortion separately.",
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", required=True, type=positive_decimal, help="Final printed width")
    parser.add_argument("--height", required=True, type=positive_decimal, help="Final printed height")
    parser.add_argument("--unit", choices=INCHES_PER_UNIT, default="in")
    parser.add_argument("--ppi", required=True, type=positive_decimal, help="Requested effective image PPI at final size")
    parser.add_argument("--artwork-scale", type=positive_decimal, default=Decimal(1), metavar="N", help="Artwork scale 1:N; width/height still mean final size")
    parser.add_argument("--pixel-width", type=positive_int)
    parser.add_argument("--pixel-height", type=positive_int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if (args.pixel_width is None) != (args.pixel_height is None):
        parser.error("provide both --pixel-width and --pixel-height")
    if args.artwork_scale < 1:
        parser.error("--artwork-scale must be at least 1 (1:N)")
    try:
        result = calculate(args.width, args.height, args.unit, args.ppi, args.artwork_scale, args.pixel_width, args.pixel_height)
        # Prevent huge numeric inputs from creating nonportable JSON infinity.
        encoded = json.dumps(result, indent=2, allow_nan=False)
    except (ArithmeticError, ValueError, OverflowError):
        parser.error("numeric inputs exceed supported calculation range")
    if args.json:
        print(encoded)
    else:
        print(f"Final: {args.width} × {args.height} {args.unit}")
        print(f"Required pixels: {result['required_pixels']['width']} × {result['required_pixels']['height']} at {args.ppi} final PPI")
        art = result["artwork_size"]
        print(f"Artwork 1:{args.artwork_scale}: {art['width']:g} × {art['height']:g} {args.unit}; {result['target_artwork_ppi']:g} artwork PPI")
        print(f"RIP enlargement: {result['rip_enlargement_percent']:g}%")
        if "image_check" in result:
            check = result["image_check"]
            print(f"Available image: {check['effective_final_ppi_width']:g} × {check['effective_final_ppi_height']:g} final PPI")
            print(f"Meets requested PPI on both axes: {check['meets_requested_ppi']}")
            print(f"Aspect ratio matches within 0.1%: {check['aspect_ratio_matches_within_0_1_percent']}")
            print(check["assumption"])
        print("Sizing arithmetic only; not a print-quality or PDF preflight certification.")


if __name__ == "__main__":
    main()
