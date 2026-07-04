# 🧬 Multi-Omics Dataset AI Finder

![Multi-Omics Dataset AI Finder cover](https://raw.githubusercontent.com/AbdelmoujoudFaris/Multi-Omics-Dataset-AI-Finder/main/cover.png)

A Streamlit app that uses the real Anthropic API — with the server-side
`web_search` tool switched on — to search GEO, ArrayExpress, PRIDE,
MetaboLights and TCGA/cBioPortal for real, verifiable public datasets
matching a biological question, then ranks and formats them for
downstream multi-omics analysis.

This is **live web-search-grounded**, not a static/hallucinated list:
Claude actually issues search queries against the public web during each
run, so accession numbers are checked against real pages rather than
recalled from training data.

## 1. Setup

```bash
pip install -r requirements.txt
```

You'll need an Anthropic API key: https://console.anthropic.com

## 2. Run

```bash
streamlit run app.py
```

This opens the app in your browser (default: http://localhost:8501).

Paste your API key into the sidebar (kept only in the browser session,
never written to disk), pick a model, and optionally set an environment
variable instead:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
streamlit run app.py
```

## 3. Usage

1. Enter a biological question (e.g. "rheumatoid arthritis synovial tissue",
   "triple-negative breast cancer metabolomics", "Parkinson's disease
   methylation").
2. Choose organism (Human / Mouse / Any).
3. Select which omics types you need (RNA-seq, Proteomics, Metabolomics,
   Epigenomics, Multi-omics integration).
4. Click **🔍 Search datasets**.

The agent returns:
- A ranked Top 5 list + secondary list of real datasets, each with
  Dataset ID, Title, Organism, Omics type, Study design, Sample size,
  Condition, Platform, Link, and relevance explanation.
- A multi-omics integration section: which datasets pair well together,
  whether batch correction is needed (and with what method), and a
  suggested analysis pipeline (DESeq2 / limma / edgeR / MOFA+ / pathway
  enrichment, etc.).

Results can be downloaded as Markdown, and previous searches in the same
session are kept in a collapsible history panel.

## 4. Notes & limits

- **Cost**: web search is billed at ~$10 per 1,000 searches plus standard
  token costs. The sidebar slider caps searches per query (default 12).
- **Verification**: this is a research-assistant tool, not a database of
  record. Always confirm accession numbers and metadata directly on the
  source repository (GEO/ArrayExpress/PRIDE/MetaboLights/TCGA) before
  using a dataset in a publication or pipeline.
- **Models**: the model dropdown lists current Claude models
  (`claude-sonnet-5` is a good default). If Anthropic ships a newer
  model string, just add it to the list in `app.py`.
- **No data storage**: this app doesn't persist searches between
  restarts — session history disappears on refresh. Add a database or
  `st.session_state` → file export if you need persistence across
  sessions.

## 5. Extending it

Natural next steps if you want to go further:
- Swap the single Claude call for a CrewAI-style multi-agent pipeline
  (one agent per database: GEO / PRIDE / MetaboLights / TCGA).
- Add a "Run DESeq2 / pathway enrichment" button that pulls the
  recommended dataset's expression matrix and runs an R/Python pipeline.
- Add login + saved searches for a multi-user SaaS deployment.
