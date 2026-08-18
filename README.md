# Smart Home Diagnostic System — Knowledge-Based Expert System

An intelligent, rule-based expert system for diagnosing and troubleshooting faults in smart home devices (lights, locks, cameras, plugs, thermostats, and hub gateways). Built using classical AI techniques: rule-based forward-chaining inference, certainty factors (CF) for confidence scoring, and fuzzy logic for interpreting continuous sensor data.

Delivered in two forms: an interactive **Jupyter Notebook** for experimentation, and a deployable **Streamlit web app** for end users.

## Objectives

- Develop a knowledge-based expert system to diagnose common smart home device faults
- Apply fuzzy logic membership functions to handle continuous sensor readings (Wi-Fi signal strength in dBm, device temperature in °C)
- Implement certainty factor (CF) propagation to express and combine diagnostic confidence
- Resolve rule conflicts using salience-based priority ordering in the Experta forward-chaining engine
- Provide a full explanation trace so users understand how each diagnosis was reached
- Package the system as an accessible Streamlit web app requiring no programming knowledge

## AI Techniques Used

- **Rule-Based Inference (Forward Chaining)** — powered by [Experta](https://github.com/nilp0inter/experta), using its RETE-based matching algorithm
- **Certainty Factors (CF)** — every symptom carries a CF in `[0.51, 1.00]`; conclusions are computed as:
  ```
  CF(conclusion) = Base_CF × min(CF(symptom_1), CF(symptom_2), …)
  ```
  Using the minimum CF across matching symptoms applies a conservative (pessimistic) combination strategy.
- **Fuzzy Logic** — converts raw sensor values (Wi-Fi dBm, temperature °C) into linguistic labels (`weak/fair/strong`, `normal/warm/high`)
- **Salience-Based Conflict Resolution** — when multiple rules match, higher-salience rules fire first, ensuring critical faults (e.g. gateway offline) are diagnosed before lower-priority issues

## System Architecture

| Layer | Component | Responsibility |
|---|---|---|
| Input | Streamlit Sidebar / ipywidgets | Collects user-selected symptom values and CF sliders |
| Pre-processing | Fuzzy Logic Module | Converts raw sensor readings to linguistic labels |
| Reasoning | `SmartHomeEngine` (Experta) | Matches facts against rules and fires conclusions |
| Output | Streamlit Main Panel | Displays ranked diagnoses and full explanation trace |

Data flows forward: raw observations enter as `Symptom` facts → optional fuzzy pre-processing → matched against the knowledge base by the inference engine → fired rules produce `Diagnosis` records, ranked by confidence and shown to the user.

## Knowledge Base — Rules

| Rule ID | Condition(s) | Diagnosis | Recommended Action | Base CF | Salience |
|---|---|---|---|---|---|
| `RULE_WEAK_SIGNAL` | disconnected + signal:weak | Device too far from router or RF interference | Move closer / add Wi-Fi extender | 0.90 | 10 |
| `RULE_GATEWAY_OFFLINE` | gateway:offline | Zigbee/Matter hub is offline — all devices affected | Check ethernet & power; reboot hub | 0.95 | 10 |
| `RULE_SYNC_ISSUE` | disconnected + signal:strong + power:on | Device has power & signal but fails to sync with hub | Factory reset: toggle power 5× rapidly | 0.80 | 9 |
| `RULE_POWER_OFF` | power:off | Physical wall switch controlling device is off | Turn the physical switch ON | 0.95 | 8 |
| `RULE_OVERHEATING` | temperature:high + response:unresponsive | Device overheating and has become unresponsive | Power off, cool 15 min, improve ventilation | 0.85 | 7 |
| `RULE_CONGESTION` | response:slow + devices_affected:multiple | Network congestion — too many devices on same channel | Switch to 5GHz or change Wi-Fi channel | 0.75 | 6 |

Every rule uses Experta's `Predicate (P)` combinator to enforce a minimum CF threshold of `> 0.5` before a fact can satisfy a rule condition, preventing low-confidence observations from triggering conclusions.

## Fuzzy Logic Module

**Wi-Fi Signal Strength** (`fuzzify_signal`)

| Input Range (dBm) | Label | Interpretation |
|---|---|---|
| ≤ −80 | `weak` | Very poor signal; likely causes disconnection |
| −80 to −60 | `fair` | Adequate signal; may cause intermittent issues |
| > −60 | `strong` | Good signal; connectivity issues are hub-related |

**Device Temperature** (`fuzzify_temperature`)

| Input Range (°C) | Label | Interpretation |
|---|---|---|
| ≤ 40 | `normal` | Safe operating temperature |
| 41 – 70 | `warm` | Elevated but tolerable; monitor closely |
| > 70 | `high` | Overheating; triggers `RULE_OVERHEATING` |

## Supported Devices

| Device | Observable Symptoms | Sensor Inputs |
|---|---|---|
| Smart Light | Connectivity, Signal, Power | Wi-Fi Signal (dBm) |
| Smart Lock | Connectivity, Signal, Power | Wi-Fi Signal (dBm) |
| Smart Camera | Connectivity, Signal, Temperature, Response | Signal (dBm), Temperature (°C) |
| Smart Plug | Connectivity, Signal, Response, Power | Wi-Fi Signal (dBm) |
| Smart Thermostat | Connectivity, Signal, Response | Wi-Fi Signal (dBm) |
| Multiple Devices | Gateway, Response, Devices Affected | None (discrete only) |

## System Workflow

1. **Select Device** — choose the malfunctioning device from a dropdown; the UI loads the relevant symptom fields for that category
2. **Configure Symptoms** — enable checkboxes, set discrete values or continuous sensor sliders (fuzzified in real time), and set a CF slider (0.51–1.00) per symptom
3. **Run Diagnosis** — declares all enabled symptoms as Experta facts, runs the engine, and renders fired rules with CF bars plus a ranked list of diagnoses and recommended actions

## Technology Stack

- **Language:** Python 3.10+
- **AI Engine:** [Experta](https://github.com/nilp0inter/experta) (RETE-based forward chaining)
- **Web UI:** Streamlit (wide layout, sidebar controls)
- **Notebook UI:** ipywidgets + IPython.display (Jupyter)
- **Dependency note:** Experta needs a `frozendict` upgrade and a `collections.Mapping` patch to run on Python 3.10+

### Key implementation notes

- `@st.cache_resource` — Experta and its dependencies are installed once and cached across Streamlit reruns
- `SmartHomeEngine.silent = True` suppresses console output in the Streamlit app, keeping the UI clean
- The knowledge base (`device_knowledge` list) is fully decoupled from the inference engine class, so rules can be added/modified without touching engine logic
- Fuzzification happens **before** fact declaration, so the engine always reasons over linguistic labels, never raw numbers
- The same core logic (engine + knowledge base + fuzzy module) powers both the Streamlit app and the Jupyter notebook

## Test Scenarios & Results

Six representative scenarios were used to validate the knowledge base and CF propagation. All fired the expected rule with correctly propagated confidence.

| # | Scenario | Evidence (CF) | Rule Fired | Final CF |
|---|---|---|---|---|
| 1 | Smart Light — Weak Signal | disconnected (0.95), signal:weak (0.90) | `RULE_WEAK_SIGNAL` | 0.81 |
| 2 | Smart Lock — Good Signal, Power On | disconnected (0.90), signal:strong (0.85), power:on (1.00) | `RULE_SYNC_ISSUE` | 0.68 |
| 3 | Smart Bulb — Physical Switch Off | power:off (1.00) | `RULE_POWER_OFF` | 0.95 |
| 4 | All Devices Offline — Hub Issue | gateway:offline (0.95) | `RULE_GATEWAY_OFFLINE` | 0.90 |
| 5 | Smart Camera — Overheating (75°C) | temperature:high (0.88), response:unresponsive (0.85) | `RULE_OVERHEATING` | 0.72 |
| 6 | Multiple Devices — Network Congestion | response:slow (0.80), devices_affected:multiple (0.90) | `RULE_CONGESTION` | 0.60 |

High-certainty single-condition inputs (Scenarios 3, 4) yield near-maximum output CF, while multi-symptom scenarios with slightly lower input CFs produce proportionally reduced output CFs — confirming correct uncertainty propagation.

## Project Structure

```
├── docs/
│   └── Smart_Home_KBS_Report.pdf   # Full project report (methodology, rules, results)
├── notebook/
│   └── Smart_Home_KBS.ipynb          # Interactive Jupyter notebook version (ipywidgets UI)
├── app/
│   └── smart_home_kbs_app.py         # Streamlit web app version
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

## Getting Started

1. Clone the repo:
   ```bash
   git clone https://github.com/USERNAME/REPO_NAME.git
   cd REPO_NAME
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the Streamlit app:
   ```bash
   streamlit run app/smart_home_kbs_app.py
   ```
   Or open the Jupyter notebook:
   ```bash
   jupyter notebook notebook/Smart_Home_KBS.ipynb
   ```

> Note: both the app and the notebook install/patch `experta` and `frozendict` at runtime (a `collections.Mapping` → `collections.abc.Mapping` compatibility patch is required for Python 3.10+).

## Future Enhancements

- Expand the knowledge base with additional device types and fault patterns
- Integrate real-time sensor data via IoT APIs
- Add machine learning-based rule suggestion from historical fault logs
- Extend the fuzzy module with more sophisticated membership functions and defuzzification strategies

## Contributing

Contributions are welcome! If you'd like to help improve the project:

1. Fork the repo
2. Create a new branch (`git checkout -b feature/your-feature`)
3. Commit your changes
4. Push the branch (`git push origin feature/your-feature`)
5. Open a Pull Request

## License

This project is available under the MIT License. See the [LICENSE](LICENSE) file for more details.
