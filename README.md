# ⚡ EnergyWatch — Smart Grid Analytics

> Pipeline de dados de consumo energético com PySpark no Databricks, modelo de previsão de demanda (Prophet) e dashboard React com alertas de pico — simulando um sistema de smart metering.

---

## 🏗️ Arquitetura

```
UCI Energy Dataset (Kaggle)
  └── Databricks (PySpark ETL)
        ├── Bronze → Silver: limpeza, tipagem, enriquecimento por zona
        ├── Silver → Gold:   agregação horária, rolling stats, z-score
        └── Export CSV para Prophet
              └── Prophet Forecast (por zona/hora)
                    └── Delta Lake / ADLS Gen2
                          └── FastAPI
                                └── React + Recharts (3 telas)
```

---

## 📁 Estrutura do Projeto

```
EnergyWatch/
├── pipeline/
│   ├── etl_pyspark.py          # ETL Bronze→Silver→Gold no Databricks
│   └── prophet_forecast.py     # Treinamento Prophet por zona + export JSON
├── api/
│   └── main.py                 # FastAPI — endpoints de consumo, forecast e alertas
├── dashboard.jsx               # React dashboard (3 telas, Recharts)
└── README.md
```

---

## 🔧 Stack Técnica

| Camada       | Tecnologia                                     |
|--------------|------------------------------------------------|
| Ingestão     | Apache Spark (PySpark) no Databricks           |
| Storage      | Delta Lake no Azure Data Lake Storage Gen2     |
| Forecasting  | Facebook Prophet (sazonalidade múltipla)       |
| Backend      | FastAPI + Pydantic + Uvicorn                   |
| Frontend     | React 18 + Recharts + CSS-in-JS                |
| Dataset      | UCI Household Electric Power Consumption       |

---

## 🚀 Setup

### 1. Dataset

```bash
kaggle datasets download -d uciml/electric-power-consumption-data-set
unzip electric-power-consumption-data-set.zip -d data/raw/
```

### 2. Pipeline Databricks

```python
# No Databricks, execute o notebook ou cole o conteúdo de:
# pipeline/etl_pyspark.py

# Ajuste as constantes no topo do arquivo:
RAW_PATH   = "dbfs:/FileStore/energy/household_power_consumption.txt"
DELTA_BASE = "abfss://energywatch@<sua_conta>.dfs.core.windows.net"
```

### 3. Forecast Prophet

```bash
pip install prophet pandas pyarrow deltalake

# Coloque os CSVs exportados pelo ETL em data/prophet_input/<zona>.csv
python pipeline/prophet_forecast.py
# Outputs: data/forecast/<zona>_forecast.json
```

### 4. FastAPI

```bash
pip install fastapi uvicorn pandas

cd api
uvicorn main:app --reload --port 8000

# Docs interativas: http://localhost:8000/docs
```

### 5. Frontend React

```bash
npm create vite@latest energywatch-ui -- --template react
cd energywatch-ui
npm install recharts

# Copie dashboard.jsx para src/App.jsx
npm run dev
# → http://localhost:5173
```

---

## 📊 Telas do Dashboard

### 1. ⚡ Consumo Atual
- KPIs em tempo real: consumo total (GW), zona crítica, anomalias, eficiência
- Gráfico de área empilhada por zona (últimas 24h)
- Barras de capacidade por zona com status (normal / alerta / crítico)

### 2. 📈 Previsão 7 Dias
- Gráfico de área com banda de confiança IC 80% (Prophet)
- BarChart com pico previsto vs. média diária
- Tabela de intervalos de confiança por dia

### 3. 🔔 Alertas
- Feed de alertas em tempo real (crítico / alerta / info / resolvido)
- Heatmap de anomalias por zona × hora (últimas 24h)
- Contadores por severidade

---

## 🧠 Detalhes Técnicos

### ETL PySpark
- **Particionamento**: `year` / `month` no Delta Lake
- **Anomaly detection**: z-score com janela deslizante de 24h (`Window.rowsBetween(-23, 0)`)
- **Zonas**: distribuição proporcional por peso fixo (simulando smart meters por região)
- **Power factor**: calculado inline: `active / √(active² + reactive²)`

### Prophet
- Sazonalidade: anual + semanal + diária (`multiplicative`)
- Regressores externos: `is_weekend`, `hour_sin`, `hour_cos` (encoding cíclico)
- Cross-validation opcional: `initial=365d / period=30d / horizon=7d`
- Métricas exportadas: MAE, RMSE, MAPE

### FastAPI
- CORS configurado para `localhost:5173` e `localhost:3000`
- Fallback simulado quando JSONs Prophet não estão disponíveis (modo dev)
- Parâmetros de query: `hours`, `days`, `limit`, `severity`

---

## 💼 Diferencial para Portfolio

- **Séries temporais + ML**: Prophet com IC explícito no dashboard
- **Engenharia de dados real**: pipeline Delta Lake completo (Bronze → Silver → Gold)
- **Domínio de energia**: terminologia correta (MW, GW, power factor, smart metering)
- **Visualização profissional**: área chart com banda de confiança, heatmap de anomalias
- **Stack moderno**: Databricks + Delta Lake + FastAPI + React — usado por utilities, energy trading, e empresas como Enel, CPFL, Neoenergia

---

## 📌 Dataset

**UCI Individual Household Electric Power Consumption**  
- 2.075.259 registros / ~47MB  
- Frequência: 1 minuto  
- Período: 2006–2010  
- Link: https://www.kaggle.com/datasets/uciml/electric-power-consumption-data-set

---

*Projeto desenvolvido para portfolio de Data Engineering + Fullstack. Todos os dados exibidos no dashboard são simulados com base em padrões reais de consumo.*
