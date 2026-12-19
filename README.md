# 📊 SaleIQ — Sales Analytics

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=flat-square&logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=flat-square&logo=numpy&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-3F4F75?style=flat-square&logo=plotly&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=flat-square&logo=css3&logoColor=white)
![Git](https://img.shields.io/badge/Git-F05032?style=flat-square&logo=git&logoColor=white)
![GitHub](https://img.shields.io/badge/GitHub-181717?style=flat-square&logo=github&logoColor=white)

SaleIQ is an interactive sales analytics platform designed to transform raw sales data into meaningful business insights through intelligent data processing, interactive visualizations, sales performance analysis, forecasting, and automated reporting.

The platform supports custom datasets and dynamically adapts its analytical capabilities to the available data, helping users understand sales trends, product performance, customer behavior, profitability, and business opportunities.

## 🚀 Live Demo

- **Live Application:** [https://saleiq.streamlit.app/](https://saleiq.streamlit.app/)
- **GitHub Repository:** [SaleIQ-Sales-Analytics](https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics)

## 📌 Key Features

- **Flexible Dataset Upload** — Supports CSV, XLS, and XLSX files up to 40 MB, with optional sample dataset exploration.
- **Intelligent Data Mapping** — Automatic encoding detection, delimiter detection, Excel worksheet selection, and dynamic column mapping.
- **Data Preprocessing** — Data validation, missing-value analysis, duplicate detection, type conversion, and data quality assessment.
- **Interactive Analytics** — Dynamic KPIs, charts, tables, filters, and dataset exploration.
- **Sales Performance Analysis** — Revenue, orders, quantity, average order value, discounts, returns, and profitability.
- **Customer and Product Analytics** — Purchasing behavior, retention, product performance, and category-level insights.
- **Forecasting and Anomaly Detection** — Historical trend analysis, sales forecasting, and unusual pattern identification.
- **Automated Business Insights** — Data-driven observations and actionable business recommendations.
- **Report Generation** — Download analytical reports in CSV, Excel, and PDF formats.
- **Responsive Interface** — Modern dashboard with Light and Dark themes.

## 📈 Analytical Workspaces

| Workspace | Functionality |
|---|---|
| Overview | Dataset summary, data quality, and analytical readiness |
| Exploratory Analysis | Descriptive statistics, distributions, correlations, and outliers |
| Intelligent Chart Explorer | Dataset-adaptive chart recommendations and interactive visualizations |
| Automated Data Discovery | Automatic identification of meaningful data patterns |
| Data Explorer | Interactive filtering and dataset exploration |
| Sales & Revenue | Sales performance, revenue, orders, and key metrics |
| Products & Categories | Product and category performance analysis |
| Customers & Retention | Customer behavior and purchasing patterns |
| Regional & Channel Performance | Geographical and sales channel analysis |
| Trends & Profitability | Historical trends, margins, and profitability |
| Forecasting & Anomaly Detection | Sales predictions and unusual trend identification |
| Business Insights & Report Center | Business recommendations and downloadable analytical reports |

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Application Framework | Streamlit |
| Data Processing | Pandas, NumPy |
| Data Visualization | Plotly |
| Excel Processing | OpenPyXL, xlrd |
| PDF Reporting | ReportLab |
| User Interface | Streamlit, CSS3 |
| Version Control | Git, GitHub |
| Deployment | Streamlit Community Cloud |

## 🔄 Application Workflow

1. Upload a custom dataset or explore the sample dataset.
2. Detect file structure and confirm relevant column mappings.
3. Validate, clean, and prepare the dataset.
4. Explore interactive dashboards and analytical workspaces.
5. Analyze sales performance, trends, and business insights.
6. Generate and download analytical reports.

All analytical results are generated from the currently selected dataset. Unsupported metrics are withheld when the required data is unavailable.

## 📐 Analytical Methodology

- Exploratory Data Analysis (EDA)
- Descriptive statistical analysis
- Correlation and IQR-based outlier detection
- Revenue and profitability analysis
- Customer and product segmentation
- Time-series analysis and forecasting
- Anomaly detection
- Data-driven business insight generation

## 📂 Dataset Compatibility

SaleIQ supports structured sales and transactional datasets, including:

- Superstore Sales Dataset
- Diwali Sales Dataset
- UCI Online Retail Dataset
- Custom retail, e-commerce, and business sales datasets

The platform adapts to different dataset structures, currencies, and available business fields without relying on fixed column names.

Dataset source: [UCI Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail)

## ⚙️ Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics.git
cd SaleIQ-Sales-Analytics
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate on Windows:

```bash
.venv\Scripts\activate
```

Activate on macOS/Linux:

```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the application

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser.

## 🔒 Data Privacy & Reliability

- Session-isolated dataset processing.
- File validation and resource safety limits.
- No fabricated analytical results.
- Financial calculations based on confirmed data mappings.
- Dataset-dependent analytics and report generation.
- Customer-level identifiers excluded from aggregate reports.

## 🎓 Internship Project

Developed as part of a Data Analyst Internship to demonstrate practical skills in data preprocessing, exploratory data analysis, statistical analysis, business intelligence, interactive dashboard development, and analytical reporting.

## 👨‍💻 Developer

**Priyam Patil**

[GitHub](https://github.com/Priyam-Patil)

---

**SaleIQ — Transforming Sales Data into Actionable Business Insights.**
