
import os
import subprocess
import sys
import time
import tempfile
from pathlib import Path

import streamlit as st
import httpx

PROJECT_DIR = Path(__file__).resolve().parent
DEMO_SCRIPT = PROJECT_DIR / "simulation" / "full_demo.py"
BASE_URL = "http://127.0.0.1:8000"

STORE_ID = "twin_test_store"
PRODUCT_ID = "twin_test_product"

st.set_page_config(
    page_title="FlashGuard Dashboard",
    page_icon="⚡",
    layout="wide"
)

st.title("⚡ FlashGuard")
st.caption("Zero-Oversell Flash Sale Management System")

st.divider()

st.subheader("Flash Sale Digital Twin")
st.write(
    "Simulate configurable customer traffic competing for limited inventory."
)

if "demo_output" not in st.session_state:
    st.session_state.demo_output = None

st.subheader("Simulation Configuration")

customers = st.select_slider(
    "Virtual customers",
    options=[
        200, 500, 1000, 2000, 5000,
        10000, 20000, 30000, 50000,
        75000, 100000
    ],
    value=200
)

stock = st.number_input(
    "Available stock",
    min_value=1,
    max_value=50000,
    value=50,
    step=1
)

if st.button(
    "▶ Run Full Flash-Sale Test",
    type="primary",
    use_container_width=True
):

    if not DEMO_SCRIPT.exists():
        st.error(f"Demo script not found: {DEMO_SCRIPT}")

    else:
        process = None

        try:
            with httpx.Client(timeout=5) as api_client:

                # Check backend
                health = api_client.get(f"{BASE_URL}/health")
                health.raise_for_status()

                # Configure simulation
                env = os.environ.copy()
                env["CUSTOMERS"] = str(customers)
                env["STOCK"] = str(stock)

                st.session_state.demo_output = None

                st.divider()
                st.subheader("🔴 Live Inventory Monitor")

                status_display = st.empty()
                metrics_display = st.empty()
                progress_display = st.empty()

                # Run simulation and capture output
                with tempfile.TemporaryFile(
                    mode="w+",
                    encoding="utf-8"
                ) as output_file:

                    process = subprocess.Popen(
                        [sys.executable, "-u", str(DEMO_SCRIPT)],
                        cwd=str(PROJECT_DIR),
                        stdout=output_file,
                        stderr=subprocess.STDOUT,
                        text=True,
                        env=env
                    )

                    start_time = time.monotonic()
                    last_inventory = None

                    while process.poll() is None:

                        elapsed = time.monotonic() - start_time

                        if elapsed > 600:
                            process.terminate()
                            process.wait()
                            raise TimeoutError(
                                "Simulation exceeded 10 minutes."
                            )

                        try:
                            inventory_response = api_client.get(
                                f"{BASE_URL}/api/eval/inventory/"
                                f"{STORE_ID}/{PRODUCT_ID}"
                            )

                            if inventory_response.status_code == 200:
                                last_inventory = inventory_response.json()

                        except httpx.RequestError:
                            pass

                        if last_inventory:
                            available = last_inventory["available_stock"]
                            reserved = last_inventory["reserved_stock"]
                            total = last_inventory["total_stock"]

                            progress = min(
                                reserved / total if total else 0,
                                1.0
                            )

                            status_display.info(
                                "Simulation running — monitoring actual database inventory."
                            )

                            with metrics_display.container():
                                col1, col2, col3 = st.columns(3)

                                col1.metric(
                                    "Available stock",
                                    available
                                )

                                col2.metric(
                                    "Reserved stock",
                                    reserved
                                )

                                col3.metric(
                                    "Initial stock",
                                    total
                                )

                            progress_display.progress(
                                progress,
                                text=f"Stock reserved: {reserved}/{total}"
                            )

                        else:
                            status_display.info(
                                "Starting simulation and initializing inventory..."
                            )

                        time.sleep(1)

                    return_code = process.returncode

                    # Read complete simulation output
                    output_file.seek(0)
                    output = output_file.read()

                # Fetch final inventory
                try:
                    final_response = api_client.get(
                        f"{BASE_URL}/api/eval/inventory/"
                        f"{STORE_ID}/{PRODUCT_ID}"
                    )

                    if final_response.status_code == 200:
                        last_inventory = final_response.json()

                except httpx.RequestError:
                    pass

                if last_inventory:
                    available = last_inventory["available_stock"]
                    reserved = last_inventory["reserved_stock"]
                    total = last_inventory["total_stock"]

                    with metrics_display.container():
                        col1, col2, col3 = st.columns(3)

                        col1.metric("Available stock", available)
                        col2.metric("Reserved stock", reserved)
                        col3.metric("Initial stock", total)

                    progress_display.progress(
                        min(reserved / total if total else 0, 1.0),
                        text=f"Final reserved stock: {reserved}/{total}"
                    )

                st.session_state.demo_output = output

                if return_code == 0:
                    status_display.success(
                        "Simulation completed successfully!"
                    )
                    st.success("FlashGuard test completed.")
                else:
                    status_display.error(
                        "Simulation failed. Check the output below."
                    )

        except httpx.RequestError:
            st.error(
                "FastAPI is not running. Start your API server first."
            )

        except TimeoutError as error:
            st.error(str(error))

        except Exception as error:
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait()

            st.error(f"Test failed: {error}")


# Display final simulation output
if st.session_state.demo_output:
    st.divider()
    st.subheader("Simulation Results")
    st.code(st.session_state.demo_output, language="text")
