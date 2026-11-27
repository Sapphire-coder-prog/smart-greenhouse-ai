# \# Smart Greenhouse AI

# 

# An AI-powered smart greenhouse monitoring and plant-care platform built with \*\*ESP32, ThingSpeak, Python, Streamlit, and Machine Learning\*\*.

# 

# The application collects environmental sensor readings, stores them locally, assesses growing conditions, and detects unusual environmental patterns using an Isolation Forest model.

# 

# \## Features

# 

# \- \*\*Live sensor integration:\*\* Fetches greenhouse readings from ThingSpeak.

# \- \*\*Data processing:\*\* Normalizes incoming sensor readings and stores them in SQLite.

# \- \*\*Environmental monitoring:\*\* Displays temperature, humidity, soil moisture, light, rain, and pump status.

# \- \*\*Anomaly detection:\*\* Uses a trained Isolation Forest model and IQR-based checks to identify unusual readings.

# \- \*\*Automatic inference:\*\* Runs anomaly predictions on newly synced records without retraining the model on every sync.

# \- \*\*Plant-care workspace:\*\* Provides plant information and environmental assessments.

# \- \*\*Interactive dashboard:\*\* Built with Streamlit and Plotly.

# 

# \## Technology Stack

# 

# | Component | Technology |

# |---|---|

# | Hardware | ESP32 and environmental sensors |

# | Data source | ThingSpeak API |

# | Backend | Python |

# | Dashboard | Streamlit |

# | Data storage | SQLite |

# | Data processing | Pandas, NumPy |

# | Machine Learning | Scikit-learn, Isolation Forest |

# | Visualization | Plotly |

# 

# \## Project Setup

# 

# \### 1. Clone the repository

# 

# ```bash

# git clone YOUR\_GITHUB\_REPOSITORY\_URL

# cd smart-greenhouse-ai

# ```

# 

# \### 2. Create a Python environment

# 

# Python 3.12 is recommended.

# 

# ```bash

# py -3.12 -m venv .venv

# .venv\\Scripts\\activate

# ```

# 

# \### 3. Install dependencies

# 

# ```bash

# python -m pip install --upgrade pip

# pip install -r requirements.txt

# ```

# 

# \### 4. Configure ThingSpeak

# 

# Copy the example environment file:

# 

# ```bash

# copy .env.example .env

# ```

# 

# Add your ThingSpeak credentials to `.env`:

# 

# ```env

# THINGSPEAK\_CHANNEL\_ID=your\_channel\_id

# THINGSPEAK\_READ\_API\_KEY=your\_read\_api\_key

# ```

# 

# Use a READ API key only. Never use or publish the WRITE API key.

# 

# \### 5. Run the dashboard

# 

# ```bash

# streamlit run app.py

# ```

# 

# \## Machine Learning

# 

# The project uses a trained Isolation Forest model for anomaly inference on newly ingested sensor records. The model is not retrained on every synchronization.

# 

# \## Deployment

# 

# The dashboard can be deployed using Streamlit Community Cloud.

# 

# Configure the following secrets in the Streamlit app settings:

# 

# ```toml

# THINGSPEAK\_CHANNEL\_ID = "your\_channel\_id"

# THINGSPEAK\_READ\_API\_KEY = "your\_read\_api\_key"

# ```

# 

# Do not commit `.env`, database files, or API credentials.

# 

# \## Repository Structure

# 

# ```text

# smart-greenhouse-ai/

# ├── app.py

# ├── config/

# ├── scripts/

# ├── src/

# │   └── greenhouse/

# ├── tests/

# ├── data/

# │   └── ml/

# ├── requirements.txt

# ├── .env.example

# ├── .gitignore

# └── README.md

# ```

# 

# \## Security

# 

# \- ThingSpeak credentials are stored outside version control.

# \- The project uses read-only ThingSpeak access.

# \- Local SQLite databases and generated data are excluded from Git.

# \- Only the ML artifacts required by the dashboard are included in the repository.

