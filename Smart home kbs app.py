import sys
import subprocess
import collections
import collections.abc

collections.Mapping = collections.abc.Mapping

import streamlit as st

st.set_page_config(
    page_title="Smart Home Diagnostic System",
    page_icon="🏠",
    layout="wide",
)

@st.cache_resource
def load_experta():
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "experta", "-q"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "frozendict", "--upgrade", "-q"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    import importlib
    if "frozendict" in sys.modules:
        del sys.modules["frozendict"]
    from experta import KnowledgeEngine, Rule, Fact, MATCH, P
    return KnowledgeEngine, Rule, Fact, MATCH, P

KnowledgeEngine, Rule, Fact, MATCH, P = load_experta()

# ── Knowledge Base ──────────────────────────────────────────────────────────

device_knowledge = [
    {
        "id":        "RULE_WEAK_SIGNAL",
        "combo":     ("connectivity:disconnected", "signal:weak"),
        "diagnosis": "The device is too far from the router, or there is RF interference.",
        "action":    "Move the device closer to the router, or install a Wi-Fi range extender.",
        "base_cf":   0.90,
    },
    {
        "id":        "RULE_SYNC_ISSUE",
        "combo":     ("connectivity:disconnected", "signal:strong", "power:on"),
        "diagnosis": "Device has power and signal but is not syncing with the smart hub.",
        "action":    "Perform a factory reset: toggle the power switch 5 times rapidly.",
        "base_cf":   0.80,
    },
    {
        "id":        "RULE_POWER_OFF",
        "combo":     ("power:off",),
        "diagnosis": "The physical wall switch controlling the device is turned off.",
        "action":    "Turn the physical switch ON to enable smart control.",
        "base_cf":   0.95,
    },
    {
        "id":        "RULE_GATEWAY_OFFLINE",
        "combo":     ("gateway:offline",),
        "diagnosis": "The Zigbee/Matter gateway hub is offline — all devices are affected.",
        "action":    "Check the hub ethernet cable and power supply; reboot if needed.",
        "base_cf":   0.95,
    },
    {
        "id":        "RULE_OVERHEATING",
        "combo":     ("temperature:high", "response:unresponsive"),
        "diagnosis": "The device is overheating and has become unresponsive.",
        "action":    "Power off the device, allow 15 minutes to cool, and improve ventilation.",
        "base_cf":   0.85,
    },
    {
        "id":        "RULE_CONGESTION",
        "combo":     ("response:slow", "devices_affected:multiple"),
        "diagnosis": "Network congestion — too many devices competing on the same channel.",
        "action":    "Switch the router to 5 GHz, or change the Wi-Fi channel in router settings.",
        "base_cf":   0.75,
    },
]

def get_kb(rule_id: str) -> dict:
    return next((r for r in device_knowledge if r["id"] == rule_id), {})

# ── Fuzzy Logic ─────────────────────────────────────────────────────────────

def fuzzify_signal(dbm: float) -> str:
    if dbm <= -80:
        return "weak"
    elif -80 < dbm <= -60:
        return "fair"
    else:
        return "strong"

def fuzzify_temperature(celsius: float) -> str:
    if celsius <= 40:
        return "normal"
    elif 40 < celsius <= 70:
        return "warm"
    else:
        return "high"

# ── Fact Classes ─────────────────────────────────────────────────────────────

class Symptom(Fact):
    pass

class Diagnosis(Fact):
    pass

# ── Inference Engine ─────────────────────────────────────────────────────────

class SmartHomeEngine(KnowledgeEngine):
    def __init__(self):
        super().__init__()
        self.trace     = []
        self.diagnoses = []

    @Rule(
        Symptom(type='connectivity', value='disconnected', cf=MATCH.c1 & P(lambda x: x > 0.5)),
        Symptom(type='signal',       value='weak',         cf=MATCH.c2 & P(lambda x: x > 0.5)),
        salience=10
    )
    def rule_weak_signal(self, c1, c2):
        kb = get_kb("RULE_WEAK_SIGNAL")
        cf = kb["base_cf"] * min(c1, c2)
        self._record("RULE_WEAK_SIGNAL", kb, cf,
                     f"connectivity=disconnected (CF={c1:.2f}), signal=weak (CF={c2:.2f})")

    @Rule(
        Symptom(type='connectivity', value='disconnected', cf=MATCH.c1 & P(lambda x: x > 0.5)),
        Symptom(type='signal',       value='strong',       cf=MATCH.c2 & P(lambda x: x > 0.5)),
        Symptom(type='power',        value='on',           cf=MATCH.c3 & P(lambda x: x > 0.5)),
        salience=9
    )
    def rule_sync_issue(self, c1, c2, c3):
        kb = get_kb("RULE_SYNC_ISSUE")
        cf = kb["base_cf"] * min(c1, c2, c3)
        self._record("RULE_SYNC_ISSUE", kb, cf,
                     f"disconnected (CF={c1:.2f}), strong signal (CF={c2:.2f}), power on (CF={c3:.2f})")

    @Rule(
        Symptom(type='power', value='off', cf=MATCH.c1 & P(lambda x: x > 0.5)),
        salience=8
    )
    def rule_power_off(self, c1):
        kb = get_kb("RULE_POWER_OFF")
        cf = kb["base_cf"] * c1
        self._record("RULE_POWER_OFF", kb, cf, f"power=off (CF={c1:.2f})")

    @Rule(
        Symptom(type='gateway', value='offline', cf=MATCH.c1 & P(lambda x: x > 0.5)),
        salience=10
    )
    def rule_gateway_offline(self, c1):
        kb = get_kb("RULE_GATEWAY_OFFLINE")
        cf = kb["base_cf"] * c1
        self._record("RULE_GATEWAY_OFFLINE", kb, cf, f"gateway=offline (CF={c1:.2f})")

    @Rule(
        Symptom(type='temperature', value='high',         cf=MATCH.c1 & P(lambda x: x > 0.5)),
        Symptom(type='response',    value='unresponsive', cf=MATCH.c2 & P(lambda x: x > 0.5)),
        salience=7
    )
    def rule_overheating(self, c1, c2):
        kb = get_kb("RULE_OVERHEATING")
        cf = kb["base_cf"] * min(c1, c2)
        self._record("RULE_OVERHEATING", kb, cf,
                     f"temperature=high (CF={c1:.2f}), response=unresponsive (CF={c2:.2f})")

    @Rule(
        Symptom(type='response',         value='slow',     cf=MATCH.c1 & P(lambda x: x > 0.5)),
        Symptom(type='devices_affected', value='multiple', cf=MATCH.c2 & P(lambda x: x > 0.5)),
        salience=6
    )
    def rule_congestion(self, c1, c2):
        kb = get_kb("RULE_CONGESTION")
        cf = kb["base_cf"] * min(c1, c2)
        self._record("RULE_CONGESTION", kb, cf,
                     f"response=slow (CF={c1:.2f}), multiple devices (CF={c2:.2f})")

    def _record(self, rule_id, kb, cf, evidence):
        self.trace.append({"rule": rule_id, "evidence": evidence, "cf": cf})
        self.diagnoses.append((rule_id, kb["diagnosis"], kb["action"], cf))

# ── Device & Symptom Config ──────────────────────────────────────────────────

DEVICE_PROFILES = {
    "  Smart Light":      {"desc": "Wi-Fi RGB bulb or LED strip",              "symptoms": ["connectivity", "signal", "power"],                    "sensors": ["signal"]},
    "  Smart Lock":       {"desc": "Connected deadbolt with hub bridge",        "symptoms": ["connectivity", "signal", "power"],                    "sensors": ["signal"]},
    "  Smart Camera":     {"desc": "Indoor / outdoor IP security camera",       "symptoms": ["connectivity", "signal", "temperature", "response"],  "sensors": ["signal", "temperature"]},
    "  Smart Plug":       {"desc": "Wi-Fi outlet with energy monitoring",       "symptoms": ["connectivity", "signal", "response", "power"],        "sensors": ["signal"]},
    "  Smart Thermostat": {"desc": "Wi-Fi programmable thermostat",             "symptoms": ["connectivity", "signal", "response"],                 "sensors": ["signal"]},
    "  Multiple Devices": {"desc": "Hub / gateway affecting all devices",       "symptoms": ["gateway", "response", "devices_affected"],            "sensors": []},
}

SYMPTOM_DEFS = {
    "connectivity":     ("Connectivity",     ["disconnected", "connected"]),
    "signal":           ("Wi-Fi Signal",     ["weak", "fair", "strong"]),
    "power":            ("Power",            ["off", "on"]),
    "gateway":          ("Gateway",          ["offline", "online"]),
    "temperature":      ("Temperature",      ["high", "warm", "normal"]),
    "response":         ("Response",         ["unresponsive", "slow", "responsive"]),
    "devices_affected": ("Devices Affected", ["multiple", "single"]),
}

# ── UI ───────────────────────────────────────────────────────────────────────

st.markdown("""
<style>
    .block-container { padding-top: 2rem; }
    .stProgress > div > div { border-radius: 4px; }
    .rule-tag { font-family: monospace; background: #fef2f2; color: #b91c1c;
                padding: 2px 8px; border-radius: 4px; font-size: 13px; }
    .diag-card { padding: 12px 16px; border-radius: 6px; margin-bottom: 10px; }
</style>
""", unsafe_allow_html=True)

st.title(" Smart Home Diagnostic System")
st.caption("Rule-based inference · Certainty factors · Fuzzy logic · Experta")

st.divider()

# ── Sidebar: Device & Symptom Controls ──────────────────────────────────────

with st.sidebar:
    st.header("Device & Symptoms")

    device_name = st.selectbox("Select device", list(DEVICE_PROFILES.keys()))
    profile = DEVICE_PROFILES[device_name]
    st.caption(profile["desc"])

    st.divider()
    st.subheader("Symptoms")

    symptom_inputs = {}
    for sym_type in profile["symptoms"]:
        label, values = SYMPTOM_DEFS[sym_type]
        use_sensor = sym_type in profile["sensors"]

        with st.expander(f"**{label}**", expanded=True):
            enabled = st.checkbox("Enable", value=True, key=f"chk_{sym_type}")

            if use_sensor and sym_type == "signal":
                raw_dbm = st.slider("Wi-Fi signal (dBm)", -100, -30, -70,
                                    disabled=not enabled, key=f"raw_{sym_type}")
                fuzzed = fuzzify_signal(raw_dbm)
                st.info(f"Fuzzified → **{fuzzed}**")
                val = fuzzed
            elif use_sensor and sym_type == "temperature":
                raw_c = st.slider("Temperature (°C)", 20, 100, 55,
                                  disabled=not enabled, key=f"raw_{sym_type}")
                fuzzed = fuzzify_temperature(raw_c)
                st.info(f"Fuzzified → **{fuzzed}**")
                val = fuzzed
            else:
                val = st.selectbox("Value", values, disabled=not enabled, key=f"val_{sym_type}")

            cf = st.slider("Certainty factor", 0.51, 1.00, 0.90, step=0.01,
                           format="%.2f", disabled=not enabled, key=f"cf_{sym_type}")

        symptom_inputs[sym_type] = {"enabled": enabled, "value": val, "cf": cf}

    st.divider()
    run_btn = st.button("  Run Diagnosis", type="primary", use_container_width=True)

# ── Main: Results ────────────────────────────────────────────────────────────

col_info, col_kb = st.columns([2, 1])

with col_info:
    st.subheader(f"Diagnostic report — {device_name}")

with col_kb:
    with st.expander("Knowledge base rules"):
        for r in device_knowledge:
            st.markdown(f"`{r['id']}` — base CF: **{r['base_cf']}**")
            st.caption(" + ".join(r["combo"]))

if run_btn:
    facts = {
        stype: {"value": data["value"], "cf": data["cf"]}
        for stype, data in symptom_inputs.items()
        if data["enabled"]
    }

    if not facts:
        st.warning("Enable at least one symptom before running the diagnosis.")
        st.stop()

    engine = SmartHomeEngine()
    engine.reset()
    for stype, data in facts.items():
        engine.declare(Symptom(type=stype, value=data["value"], cf=data["cf"]))
    engine.run()

    if not engine.trace:
        st.warning("No rules matched. Try adjusting symptom values or raise CF values above 0.5.")
        st.stop()

    # ── Fired Rules ──────────────────────────────────────────────────────────
    st.markdown("#### Fired rules")
    for entry in engine.trace:
        cf = entry["cf"]
        color = "#16a34a" if cf >= 0.8 else "#d97706" if cf >= 0.6 else "#dc2626"
        c1, c2 = st.columns([3, 1])
        with c1:
            st.markdown(f'<span class="rule-tag">{entry["rule"]}</span>', unsafe_allow_html=True)
            st.caption(f"Evidence: {entry['evidence']}")
            st.progress(cf)
        with c2:
            st.metric("CF", f"{cf:.0%}")

    st.divider()

    # ── Ranked Diagnoses ─────────────────────────────────────────────────────
    st.markdown("#### Diagnoses — ranked by confidence")
    ranked = sorted(engine.diagnoses, key=lambda x: x[3], reverse=True)
    medals = ["🥇", "🥈", "🥉"]

    for i, (rule_id, diagnosis, action, cf) in enumerate(ranked):
        color = "#dcfce7" if cf >= 0.8 else "#fef9c3" if cf >= 0.6 else "#fee2e2"
        border = "#16a34a" if cf >= 0.8 else "#d97706" if cf >= 0.6 else "#dc2626"
        medal = medals[i] if i < 3 else f"#{i+1}"

        st.markdown(f"""
        <div style="border-left: 4px solid {border}; background: {color};
                    padding: 14px 16px; border-radius: 0 8px 8px 0; margin-bottom: 12px;">
            <div style="display:flex; justify-content:space-between; margin-bottom:6px">
                <span style="font-weight:600; font-size:15px">{medal} &nbsp; {rule_id}</span>
                <span style="font-size:13px; color:{border}; font-weight:600">{cf:.0%} confidence</span>
            </div>
            <div style="font-size:13px; color:#374151; margin-bottom:4px">🔍 {diagnosis}</div>
            <div style="font-size:13px; color:#166534"> <em>{action}</em></div>
        </div>
        """, unsafe_allow_html=True)

    st.divider()

    # ── Explanation Trace ────────────────────────────────────────────────────
    with st.expander("Full explanation trace"):
        for i, entry in enumerate(engine.trace, 1):
            cf = entry["cf"]
            st.markdown(f"**Step {i}: `{entry['rule']}`**")
            st.caption(f"Evidence: {entry['evidence']}")
            st.progress(cf, text=f"{cf:.0%} certainty")
            st.write("")

else:
    st.info("Configure symptoms in the sidebar and click **Run Diagnosis**.")

    st.markdown("#### How it works")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**1. Select device**")
        st.caption("Choose the smart device that's misbehaving from the sidebar.")
    with col2:
        st.markdown("**2. Set symptoms**")
        st.caption("Enable observed symptoms, set raw sensor readings, and adjust certainty factors.")
    with col3:
        st.markdown("**3. Run diagnosis**")
        st.caption("The expert system fires matching rules and ranks diagnoses by confidence.")

    st.markdown("#### Rule salience (priority)")
    salience_data = {
        "Rule": ["RULE_WEAK_SIGNAL", "RULE_GATEWAY_OFFLINE", "RULE_SYNC_ISSUE",
                 "RULE_POWER_OFF", "RULE_OVERHEATING", "RULE_CONGESTION"],
        "Salience": [10, 10, 9, 8, 7, 6],
        "Base CF": [0.90, 0.95, 0.80, 0.95, 0.85, 0.75],
    }
    st.dataframe(salience_data, use_container_width=True, hide_index=True)
