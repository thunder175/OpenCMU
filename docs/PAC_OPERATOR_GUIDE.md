# PAC in OpenCMU 0.9.9 Alpha

PAC integration in this candidate covers sign-in, current booking review, adoption of the booking and its attached SimBrief plan, and inbound company messages. OpenCMU records the leg in its local FLT LOG. Use the PAC website and standalone PAC ACARS for live airline tracking, dispatch downlinks and PIREP filing.

## Install and launch SoftCDU

Windows pilots need Python 3.11 or later with Tkinter. Extract the OpenCMU ZIP and open `Start_OpenCMU.bat`. To use X-Plane telemetry, open PowerShell in the extracted folder and run:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe softcdu.py
```

On Debian or Ubuntu, install Python, Tkinter and the virtual environment package. From the extracted folder, run:

```sh
sudo apt install python3 python3-tk python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python softcdu.py
```

Other Linux distributions provide equivalent Python and Tkinter packages. A graphical session is required. SoftCDU can review bookings without X-Plane or cockpit hardware. Local flight recording uses the `websockets` dependency and the read-only Web API in X-Plane 12.1.1 or later, normally on port 8086. To enable acquisition, choose **Configuration → Session → Configure simulator telemetry**. [Telemetry configuration](INSTALL.md#shared-home-softcdu-runtime)

## Connect and adopt a booking

1. In **Configuration → Session → Configure PAC reporting**, enable PAC and enter the HTTPS server origin supplied by your airline. Return to the startup selector.
2. In **COMMS CONFIG**, select your ATC and weather providers. Select **PAC** for native company uplinks, or **Hoppie** if you use the Hoppie company path. These choices are independent of the PAC flight reporting setting. A PAC-only setup can select **OFF** for ATC and all weather products and use PAC without Hoppie. Apply any changes.
3. Launch **Live Simulation**. In SoftCDU choose **Session → Connect to PAC**, enter your pilot ID and use the masked password prompt. The password and the session key stay in memory. A normal disconnect revokes the session key. After an abrupt exit, revoke an outstanding OpenCMU key through PAC account management if available, or contact PAC staff.
4. In **FLT INIT**, select **PAC BOOKING**. Review the flight number, ATC callsign, route, aircraft and registration. NEXT shows the release, cargo and available company NOTAM titles. Use the PAC website for the full release, manifest, load plan, NOTOC and release signature. If PAC has no attached OFP, import it on the PAC website or enter the ATC callsign from the website in FLT INIT. OpenCMU imports the OFP attached to the current booking. Changes to the latest unrelated SimBrief OFP do not replace it.
5. Press **ADOPT BOOKING** twice. This initializes the shared local leg. Review its times and fuel in **FLT LOG**. After restarting, reconnect to the same PAC account, use **RESTORE BOOKING**, then use **RESUME** in FLT LOG when simulator evidence permits. A replacement booking requires a new local leg.
6. When PAC is the selected AOC provider and the booking prefers native communications, **RCVD MSGS** shows the PAC booking’s printer uplinks, including issued loadsheets and dispatch advisories. Entries carry PAC NATIVE provenance and respect the booking’s effective transport preference. Use **Session → Disconnect from PAC** to end synchronization.

The Windows captain runtime can use an existing PAC bearer key through the process environment. Set the expected pilot under `va_reporting.pilot` in the private settings and provide `OPENCMU_PAC_TOKEN` to that runtime before launch. **FLT INIT → PAC BOOKING → PAC CONNECT** uses it. Keep the key out of configuration files, scripts and shell history. OpenCMU leaves externally supplied keys under the operator’s control.

A completed local leg shows **PAC FILING UNAVAILABLE** in FLT LOG. Complete the airline filing in the PAC client. [Assessment and upstream requirements](V099_ASSESSMENT.md)

For rollback to v0.9.8, use a separate settings directory. Keep a backup of the
v0.9.9 profile so its PAC-bound flight log can be opened again with v0.9.9.
