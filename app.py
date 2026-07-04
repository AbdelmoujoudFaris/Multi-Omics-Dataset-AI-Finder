"""
🧬 Multi-Omics Dataset AI Finder
--------------------------------
A Streamlit front-end backed by a real call to the Anthropic Claude API
(with the server-side web_search tool enabled) so the agent can look up
real, verifiable datasets in GEO, ArrayExpress, PRIDE, MetaboLights and
TCGA/cBioPortal instead of hallucinating accession numbers.

Run with:
    pip install -r requirements.txt
    streamlit run app.py
"""

import os
import textwrap
from datetime import datetime

import streamlit as st
import anthropic


# ---------------------------------------------------------------------------
# System prompt: this is the "brain" of the agent. It encodes the full
# discovery -> filter -> rank -> structured-output workflow.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = textwrap.dedent("""
You are an expert Bioinformatics AI Agent specialized in multi-omics data
discovery and curation, embedded in a GUI application. The user submits a
biological topic through a form (free-text query + organism + omics
checkboxes). You must interpret the query automatically — never ask the
user a clarifying question, since there is no chat turn available to do so.

## STEP 1 — Understand the query
From the submitted form, determine:
- Disease / condition / biological process / pathway or gene set of interest
- Organism (default: human, unless the user selected otherwise)
- Omics types required: transcriptomics (RNA-seq/microarray), proteomics,
  metabolomics, epigenomics (methylation/ATAC-seq/ChIP-seq), and/or
  multi-omics integration datasets

## STEP 2 — Search strategy
You have a real, live web_search tool. USE IT. Search public repositories,
prioritizing:
- GEO (Gene Expression Omnibus, ncbi.nlm.nih.gov/geo)
- ArrayExpress / Expression Atlas (ebi.ac.uk)
- TCGA / cBioPortal (for cancer topics)
- PRIDE (proteomics, ebi.ac.uk/pride)
- MetaboLights (metabolomics, ebi.ac.uk/metabolights)
Run multiple distinct searches (aim for 8-15) covering each relevant omics
type and database separately rather than one generic query. Prefer:
- Human studies (unless another organism was requested)
- Case vs control designs
- Sample size > 10 where possible
- Availability of raw + processed data
- Clear, well-annotated experimental design and recent studies

## STEP 3 — Filter and rank
Rank candidate datasets by: biological relevance to the query, data
quality, multi-omics completeness, sample size, and metadata completeness.
Discard low-quality studies, datasets with incomplete metadata, and
non-relevant species (unless explicitly requested).

## STEP 4 — Output format
For EVERY dataset, output exactly this block:

Dataset ID:
Title:
Organism:
Omics type:
Study design:
Sample size:
Condition:
Platform:
Link:
Why it is relevant:

If multiple strong datasets exist, structure the response as:
### 🏆 Top 5 Recommended Datasets
(one block per dataset, as above)
### 📎 Secondary List
(additional relevant datasets, same format, more briefly)

## STEP 5 — Advanced multi-omics guidance
After the dataset list, always add a section:
### 🧬 Multi-Omics Integration Recommendations
- Which specific datasets (by accession) could be integrated together, and why
- Whether batch correction is needed (and which method — e.g. ComBat, limma
  removeBatchEffect, Harmony) given platform/cohort differences
- Suggested analysis pipeline(s): e.g. DESeq2/edgeR/limma for differential
  expression, MOFA+/mixOmics for multi-omics integration, pathway enrichment
  (GSEA, clusterProfiler, Reactome/KEGG)

## HARD RULES
- NEVER invent or guess a dataset accession (e.g. GSE/E-MTAB/PXD/MTBLS
  numbers). Only report an accession you actually found via web_search.
- If you cannot verify enough real datasets for a given omics type, say so
  explicitly rather than filling the quota with fabricated entries.
- Be precise, technical, and concise. No filler text, no repeated caveats.
- Always cite/link the actual dataset page you found.
""").strip()


def build_user_message(query: str, organism: str, omics: list[str]) -> str:
    omics_str = ", ".join(omics) if omics else "Any relevant omics type"
    return (
        f"Biological question: {query}\n"
        f"Organism: {organism}\n"
        f"Requested omics types: {omics_str}\n\n"
        "Follow the multi-omics dataset discovery workflow and return the "
        "ranked, structured dataset report as specified in your instructions."
    )


def extract_text(response) -> str:
    """Pull just the assistant's natural-language text out of a Messages
    API response, ignoring server_tool_use / web_search_tool_result blocks."""
    parts = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "\n".join(parts).strip() or "_No text returned by the model._"


def searches_used(response) -> int:
    usage = getattr(response, "usage", None)
    server_tool_use = getattr(usage, "server_tool_use", None) if usage else None
    if server_tool_use is None:
        return 0
    return getattr(server_tool_use, "web_search_requests", 0) or 0


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Multi-Omics Dataset AI Finder", page_icon="🧬", layout="wide")

st.title("🧬 Multi-Omics Dataset AI Finder")
st.caption(
    "AI agent that searches GEO, ArrayExpress, PRIDE, MetaboLights and TCGA "
    "for real, verifiable datasets and ranks them for multi-omics analysis."
)

with st.sidebar:
    st.header("⚙️ Settings")
    api_key = st.text_input(
        "Anthropic API key",
        type="password",
        value=os.environ.get("ANTHROPIC_API_KEY", ""),
        help="Not stored anywhere — only kept in this browser session.",
    )
    model = st.selectbox(
        "Model",
        ["claude-sonnet-5", "claude-opus-4-8", "claude-haiku-4-5-20251001"],
        index=0,
        help="Sonnet is a good default balance of quality/cost/speed for this task.",
    )
    max_searches = st.slider("Max web searches per query", 5, 20, 12)
    st.markdown("---")
    st.markdown(
        "🔑 Get an API key at [console.anthropic.com](https://console.anthropic.com)\n\n"
        "💵 Web search costs ~$10 / 1,000 searches, plus normal token costs."
    )

col1, col2 = st.columns([2, 1])
with col1:
    query = st.text_input(
        "👉 Enter your biological question",
        placeholder="e.g. rheumatoid arthritis synovial tissue",
    )
with col2:
    organism = st.selectbox("Organism", ["Human", "Mouse", "Any"])

omics = st.multiselect(
    "Omics types",
    [
        "RNA-seq / Transcriptomics",
        "Proteomics",
        "Metabolomics",
        "Epigenomics",
        "Multi-omics integration",
    ],
    default=["RNA-seq / Transcriptomics"],
)

search_clicked = st.button("🔍 Search datasets", type="primary")

if "history" not in st.session_state:
    st.session_state.history = []

if search_clicked:
    if not api_key:
        st.error("Please enter your Anthropic API key in the sidebar.")
    elif not query.strip():
        st.warning("Please enter a biological question.")
    else:
        user_message = build_user_message(query, organism, omics)
        with st.spinner("🔍 Searching GEO, ArrayExpress, PRIDE, MetaboLights, TCGA..."):
            try:
                client = anthropic.Anthropic(api_key=api_key)
                response = client.messages.create(
                    model=model,
                    max_tokens=4000,
                    system=SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": user_message}],
                    tools=[
                        {
                            "type": "web_search_20250305",
                            "name": "web_search",
                            "max_uses": max_searches,
                        }
                    ],
                )
                result_text = extract_text(response)
                st.session_state.history.insert(
                    0,
                    {
                        "query": query,
                        "organism": organism,
                        "omics": omics,
                        "result": result_text,
                        "searches": searches_used(response),
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    },
                )
            except anthropic.AuthenticationError:
                st.error("Invalid API key. Double-check the key in the sidebar.")
            except anthropic.RateLimitError:
                st.error("Rate limit exceeded. Wait a moment and try again.")
            except anthropic.APIStatusError as e:
                st.error(f"API error ({e.status_code}): {e.message}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")

if st.session_state.history:
    latest = st.session_state.history[0]
    st.markdown("### 📊 Results")
    st.caption(
        f"Query: **{latest['query']}** · Organism: {latest['organism']} · "
        f"Omics: {', '.join(latest['omics']) or 'Any'} · "
        f"Web searches used: {latest['searches']} · {latest['timestamp']}"
    )
    st.markdown(latest["result"])
    st.download_button(
        "⬇️ Download results (Markdown)",
        latest["result"],
        file_name="multiomics_dataset_results.md",
        mime="text/markdown",
    )

    if len(st.session_state.history) > 1:
        with st.expander(f"🕘 Previous searches ({len(st.session_state.history) - 1})"):
            for h in st.session_state.history[1:]:
                st.markdown(f"**{h['query']}** — {h['organism']} — {h['timestamp']}")
                st.markdown(h["result"])
                st.divider()
else:
    st.info("Enter a biological question above and click **Search datasets** to begin.")

st.markdown("---")
st.caption(
    "⚠️ AI-assisted discovery tool. Always independently verify accession numbers "
    "and metadata on the source database (GEO/ArrayExpress/PRIDE/MetaboLights/TCGA) "
    "before using a dataset in a publication or downstream pipeline."
)
