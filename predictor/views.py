from django.shortcuts import render
import pandas as pd
import matplotlib
matplotlib.use('Agg')  # ✅ Use non-GUI backend for Django
import matplotlib.pyplot as plt
import os
from django.conf import settings


# 🔹 Load Appliance List from Excel
appliance_df = pd.read_excel("Appliances_List.xlsx")


# 🔹 KSEB Bill Calculation Function (2023–24 tariff)
def calculate_kseb_bill(units):
    """
    Calculate bill based on KSEB LT-I Domestic tariff (Nov 2023–June 2024).
    :param units: Total units consumed (kWh)
    :return: total_bill, breakdown (dict)
    """

    energy_charge = 0
    breakdown = {}

    # Fixed charges (single phase, per month)
    fixed_charges = [
        (0, 50, 40),
        (51, 100, 65),
        (101, 150, 85),
        (151, 200, 120),
        (201, 250, 130),
        (251, 300, 150),
        (301, 350, 175),
        (351, 400, 200),
        (401, 500, 230),
        (501, float("inf"), 260),
    ]

    # Telescopic energy slabs (0–250 units)
    telescopic_slabs = [
        (0, 50, 3.25),
        (51, 100, 4.05),
        (101, 150, 5.10),
        (151, 200, 6.95),
        (201, 250, 8.20),
    ]

    # Non-telescopic (above 250)
    non_telescopic_slabs = [
        (0, 300, 6.40),
        (301, 350, 7.25),
        (351, 400, 7.60),
        (401, 500, 7.90),
        (501, float("inf"), 8.80),
    ]

    if units <= 250:
        # Telescopic billing
        for low, high, rate in telescopic_slabs:
            if units > low:
                consumed = min(units, high) - low
                charge = consumed * rate
                energy_charge += charge
                breakdown[f"{low+1}-{min(units, high)} units @ ₹{rate}"] = charge
    else:
        # Non-telescopic billing
        for low, high, rate in non_telescopic_slabs:
            if units <= high:
                energy_charge = units * rate
                breakdown[f"All {units} units @ ₹{rate}"] = energy_charge
                break

    # Fixed charge selection
    fc = 0
    for low, high, charge in fixed_charges:
        if low <= units <= high:
            fc = charge
            break

    total_bill = energy_charge + fc
    breakdown["Fixed Charge"] = fc

    # Govt. duty (10% of energy charge only)
    duty = 0.10 * energy_charge
    total_bill += duty
    breakdown["Govt. Duty (10%)"] = duty

    return round(total_bill, 2), breakdown


# 🔹 Views
def home(request):
    return render(request, "home.html")


def input_page(request):
    """
    Handle the appliance selection form:
    - read appliance from Excel (appliance_df)
    - parse quantity and duration
    - compute units (kWh) = (watt * hours * quantity) / 1000
    - compute bill using calculate_kseb_bill(units)
    - generate a breakdown chart saved to static and pass chart_url to template
    """
    appliances = appliance_df['Appliance'].tolist()

    if request.method == "POST":
        appliance = request.POST.get('appliance')
        duration = request.POST.get('duration', '').strip()
        quantity_raw = request.POST.get('quantity', '1')

        # ✅ Parse quantity safely
        try:
            quantity = max(1, int(float(quantity_raw)))
        except Exception:
            quantity = 1

        # ✅ Get watt value robustly from Excel (handles "100W", "100 W", or just "100")
        try:
            watt_raw = appliance_df.loc[appliance_df['Appliance'] == appliance, 'Minimum'].values[0]
            watt_str = str(watt_raw)
            digits = ''.join(ch for ch in watt_str if (ch.isdigit() or ch == '.'))
            watt = int(float(digits)) if digits else 0
        except Exception:
            watt = 0

        # ✅ Parse duration into hours (supports hours, days, weeks, months, years, minutes, seconds)
        hours = 1  # default fallback
        duration_display = duration or "1 hour"
        if duration:
            try:
                parts = duration.split()
                if len(parts) == 1:
                    token = parts[0]
                    num_chars = ''.join(ch for ch in token if (ch.isdigit() or ch == '.'))
                    unit_chars = ''.join(ch for ch in token if ch.isalpha()).lower()
                    value = float(num_chars) if num_chars else 1.0
                    unit = unit_chars or 'hour'
                else:
                    value = float(parts[0])
                    unit = parts[1].lower()
            except Exception:
                value = 1.0
                unit = 'hour'

            if 'hour' in unit or unit in ['h', 'hrs', 'hr']:
                hours = value
            elif 'day' in unit:
                hours = value * 24
            elif 'week' in unit:
                hours = value * 7 * 24
            elif 'month' in unit:
                hours = value * 30 * 24
            elif 'year' in unit:
                hours = value * 365 * 24
            elif 'min' in unit:
                hours = value / 60
            elif 'sec' in unit:
                hours = value / 3600
            else:
                hours = value

            duration_display = f"{value} {unit}"
        else:
            duration_display = "1 hour"
            hours = 1

        # ✅ Compute units (kWh)
        units = (watt * hours * quantity) / 1000.0

        # ✅ Calculate bill using piecewise tariff function
        bill, breakdown = calculate_kseb_bill(units)

        # ✅ Generate bar chart of breakdown
        try:
            labels = list(dict(breakdown).keys())
            values = list(dict(breakdown).values())

            plt.figure(figsize=(8, 4.5))
            plt.bar(range(len(values)), values)
            plt.xticks(range(len(values)), labels, rotation=45, ha='right')
            plt.ylabel("Amount (₹)")
            plt.title("Bill Breakdown")
            plt.tight_layout()

            # Save to static folder
            try:
                static_dir = settings.STATICFILES_DIRS[0]
            except Exception:
                static_dir = os.path.join(settings.BASE_DIR, "static")

            if not os.path.exists(static_dir):
                os.makedirs(static_dir, exist_ok=True)

            chart_path = os.path.join(static_dir, "bill_chart.png")
            plt.savefig(chart_path)
            plt.close()
            chart_url = "/static/bill_chart.png"
        except Exception:
            chart_url = None

        # ✅ Render output page
        return render(request, "output.html", {
            "appliance": appliance,
            "quantity": quantity,
            "duration": duration_display,
            "watt": watt,
            "hours": hours,
            "units": round(units, 3),
            "bill": bill,
            "breakdown": breakdown.items(),
            "chart_url": chart_url
        })

    # ✅ GET request: show input form
    return render(request, "input.html", {"appliances": appliances})