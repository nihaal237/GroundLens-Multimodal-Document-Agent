import { useState, useRef, useCallback, useEffect } from "react";

const API_BASE = "http://localhost:8000";
const DOCUMENT_STORAGE_KEY = "groundlens.document";

function readSavedDocument() {
  try {
    const saved = JSON.parse(localStorage.getItem(DOCUMENT_STORAGE_KEY));
    return typeof saved?.pdf_id === "string" ? saved : null;
  } catch {
    return null;
  }
}

export default function App() {
  const [selectedDocument, setSelectedDocument] = useState(readSavedDocument);
  const { pdf_id: pdfId, filename: fileName, num_chunks: numChunks } = selectedDocument ?? {};
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [pageImageUrl, setPageImageUrl] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  const [history, setHistory] = useState([]);
  const fileInputRef = useRef(null);

  useEffect(() => {
    try {
      if (selectedDocument) {
        localStorage.setItem(DOCUMENT_STORAGE_KEY, JSON.stringify(selectedDocument));
      } else {
        localStorage.removeItem(DOCUMENT_STORAGE_KEY);
      }
    } catch {
      // The current document remains available for this page session.
    }
  }, [selectedDocument]);

  const uploadFile = useCallback(async (file) => {
    if (uploading || loading) return;
    if (!file || !file.name.toLowerCase().endsWith(".pdf")) {
      alert("Please upload a PDF file.");
      return;
    }
    setUploading(true);

    const form = new FormData();
    form.append("file", file);

    try {
      const res = await fetch(`${API_BASE}/upload`, { method: "POST", body: form });
      if (!res.ok) throw new Error(await res.text());
      setSelectedDocument(await res.json());
      setResult(null);
      setPageImageUrl(null);
      setHistory([]);
    } catch (err) {
      alert(`Upload failed: ${err.message}`);
    } finally {
      setUploading(false);
    }
  }, [uploading, loading]);

  async function handleAsk() {
    if (!pdfId || uploading || loading || !question.trim()) return;
    setLoading(true);
    setResult(null);

    try {
      const res = await fetch(`${API_BASE}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pdf_id: pdfId, question }),
      });
      if (res.status === 404) {
        setSelectedDocument(null);
        setPageImageUrl(null);
        setHistory([]);
        throw new Error("This document is no longer available. Upload it again.");
      }
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setResult(data);
      setHistory((h) => [{ question, ...data }, ...h].slice(0, 5));
      if (data.page_num !== null) {
        setPageImageUrl(`${API_BASE}/page-image/${pdfId}/${data.page_num}?t=${Date.now()}`);
      } else {
        setPageImageUrl(null);
      }
    } catch (err) {
      alert(`Question failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  function handleDrop(e) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) uploadFile(file);
  }

  return (
    <div style={styles.page}>
      <GlobalStyles />
      <div style={styles.container}>
        <header style={styles.header}>
          <div style={styles.logoRow}>
            <div style={styles.logoIcon}>◈</div>
            <h1 style={styles.title}>GroundLens</h1>
          </div>
          <p style={styles.subtitle}>
            Ask questions grounded in the actual layout of your document — tables, scans, and text alike.
          </p>
        </header>

        {/* Upload zone */}
        <div
          style={{
            ...styles.dropZone,
            ...(isDragging ? styles.dropZoneActive : {}),
            ...(pdfId ? styles.dropZoneCompact : {}),
          }}
          onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept="application/pdf"
            style={{ display: "none" }}
            onChange={(e) => uploadFile(e.target.files[0])}
          />
          {uploading ? (
            <div style={styles.dropZoneContent}>
              <Spinner />
              <span style={styles.dropZoneText}>Ingesting document…</span>
            </div>
          ) : pdfId ? (
            <div style={styles.dropZoneContent}>
              <span style={styles.checkIcon}>✓</span>
              <div>
                <div style={styles.fileNameCompact}>{fileName}</div>
                <div style={styles.chunkCount}>{numChunks} chunks indexed — click to replace</div>
              </div>
            </div>
          ) : (
            <div style={styles.dropZoneContent}>
              <span style={styles.uploadIcon}>⇧</span>
              <span style={styles.dropZoneText}>Drop a PDF here, or click to browse</span>
            </div>
          )}
        </div>

        {/* Ask box */}
        <div style={{ ...styles.askCard, opacity: pdfId ? 1 : 0.5 }}>
          <div style={styles.askRow}>
            <input
              type="text"
              placeholder="Ask something about this document…"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAsk()}
              disabled={!pdfId || loading || uploading}
              style={styles.input}
            />
            <button onClick={handleAsk} disabled={!pdfId || loading || uploading} style={styles.askButton}>
              {loading ? <Spinner small /> : "Ask →"}
            </button>
          </div>
        </div>

        {/* Answer */}
        {result && (
          <div style={styles.answerCard} key={result.answer}>
            <div style={styles.answerHeader}>
              <span style={styles.answerLabel}>Answer</span>
              <ConfidenceBadge level={result.confidence} />
            </div>
            <p style={styles.answerText}>{result.answer}</p>

            <div style={styles.groundingRow}>
              <span style={styles.groundingIcon}>▤</span>
              <div>
                <div style={styles.groundingLabel}>Grounded in — page {result.page_num}</div>
                <div style={styles.groundingText}>{result.grounding || "—"}</div>
              </div>
            </div>

            {pageImageUrl && (
              <PageWithHighlight
                imageUrl={pageImageUrl}
                bbox={result.bbox}
                pageWidthPt={result.page_width_pt}
                pageHeightPt={result.page_height_pt}
              />
            )}
          </div>
        )}

        {/* History */}
        {history.length > 1 && (
          <div style={styles.historySection}>
            <div style={styles.historyTitle}>Previous questions</div>
            {history.slice(1).map((h, i) => (
              <div key={i} style={styles.historyItem} onClick={() => { setQuestion(h.question); }}>
                <span style={styles.historyQ}>{h.question}</span>
                <ConfidenceBadge level={h.confidence} small />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function PageWithHighlight({ imageUrl, bbox, pageWidthPt, pageHeightPt }) {
  const hasBox = bbox && pageWidthPt && pageHeightPt;
  let boxStyle = null;
  if (hasBox) {
    const [x0, y0, x1, y1] = bbox;
    boxStyle = {
      position: "absolute",
      left: `${(x0 / pageWidthPt) * 100}%`,
      top: `${(y0 / pageHeightPt) * 100}%`,
      width: `${((x1 - x0) / pageWidthPt) * 100}%`,
      height: `${((y1 - y0) / pageHeightPt) * 100}%`,
      border: "2.5px solid #f43f5e",
      background: "rgba(244, 63, 94, 0.14)",
      borderRadius: 4,
      pointerEvents: "none",
      animation: "pulseBox 1.6s ease-in-out infinite",
    };
  }

  return (
    <div style={styles.pageImageWrap}>
      <img src={imageUrl} alt="source page" style={styles.pageImage} />
      {boxStyle && <div style={boxStyle} />}
    </div>
  );
}

function ConfidenceBadge({ level, small }) {
  const config = {
    high: { color: "#059669", bg: "#ecfdf5", icon: "●", label: "High confidence" },
    medium: { color: "#d97706", bg: "#fffbeb", icon: "●", label: "Medium confidence" },
    low: { color: "#dc2626", bg: "#fef2f2", icon: "●", label: "Low confidence" },
  };
  const c = config[level] || { color: "#6b7280", bg: "#f3f4f6", icon: "○", label: level || "unknown" };
  return (
    <span
      style={{
        display: "inline-flex", alignItems: "center", gap: 5,
        fontSize: small ? 11 : 12, fontWeight: 600, color: c.color,
        background: c.bg, padding: small ? "2px 8px" : "4px 10px",
        borderRadius: 999, whiteSpace: "nowrap",
      }}
    >
      <span style={{ fontSize: 8 }}>{c.icon}</span> {small ? level : c.label}
    </span>
  );
}

function Spinner({ small }) {
  const size = small ? 16 : 28;
  return (
    <div
      style={{
        width: size, height: size, borderRadius: "50%",
        border: `${small ? 2 : 3}px solid rgba(255,255,255,0.25)`,
        borderTopColor: small ? "#fff" : "#6366f1",
        animation: "spin 0.7s linear infinite",
      }}
    />
  );
}

function GlobalStyles() {
  return (
    <style>{`
      @keyframes spin { to { transform: rotate(360deg); } }
      @keyframes pulseBox {
        0%, 100% { box-shadow: 0 0 0 0 rgba(244,63,94,0.4); }
        50% { box-shadow: 0 0 0 6px rgba(244,63,94,0); }
      }
      @keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }
      body { margin: 0; }
    `}</style>
  );
}

const styles = {
  page: {
    minHeight: "100vh",
    background: "linear-gradient(160deg, #0f0f1a 0%, #1a1a2e 45%, #16213e 100%)",
    fontFamily: "'Segoe UI', system-ui, sans-serif",
    padding: "48px 16px",
  },
  container: { maxWidth: 680, margin: "0 auto" },
  header: { marginBottom: 32, textAlign: "center" },
  logoRow: { display: "flex", alignItems: "center", justifyContent: "center", gap: 10, marginBottom: 8 },
  logoIcon: { fontSize: 26, color: "#818cf8" },
  title: { fontSize: 30, fontWeight: 700, color: "#f4f4f5", margin: 0, letterSpacing: -0.5 },
  subtitle: { color: "#a1a1aa", fontSize: 14, maxWidth: 440, margin: "0 auto" },

  dropZone: {
    border: "2px dashed #3f3f56",
    borderRadius: 16,
    padding: "36px 24px",
    textAlign: "center",
    cursor: "pointer",
    background: "rgba(255,255,255,0.02)",
    transition: "all 0.2s ease",
    marginBottom: 20,
  },
  dropZoneActive: { borderColor: "#818cf8", background: "rgba(129,140,248,0.08)" },
  dropZoneCompact: { padding: "16px 24px", textAlign: "left", borderStyle: "solid", borderColor: "#2d2d44" },
  dropZoneContent: { display: "flex", alignItems: "center", justifyContent: "center", gap: 12 },
  uploadIcon: { fontSize: 22, color: "#818cf8" },
  checkIcon: {
    fontSize: 16, color: "#fff", background: "#22c55e", borderRadius: "50%",
    width: 26, height: 26, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
  },
  dropZoneText: { color: "#d4d4d8", fontSize: 14, fontWeight: 500 },
  fileNameCompact: { color: "#f4f4f5", fontSize: 14, fontWeight: 600 },
  chunkCount: { color: "#71717a", fontSize: 12, marginTop: 2 },

  askCard: { marginBottom: 24, transition: "opacity 0.2s" },
  askRow: { display: "flex", gap: 10 },
  input: {
    flex: 1, padding: "13px 16px", borderRadius: 12, border: "1px solid #2d2d44",
    background: "rgba(255,255,255,0.03)", color: "#f4f4f5", fontSize: 14, outline: "none",
  },
  askButton: {
    padding: "0 22px", borderRadius: 12, border: "none",
    background: "linear-gradient(135deg, #6366f1, #8b5cf6)", color: "#fff",
    fontWeight: 600, fontSize: 14, cursor: "pointer", minWidth: 64,
    display: "flex", alignItems: "center", justifyContent: "center",
  },

  answerCard: {
    background: "rgba(255,255,255,0.04)", border: "1px solid #2d2d44", borderRadius: 16,
    padding: 24, marginBottom: 20, animation: "fadeIn 0.3s ease",
  },
  answerHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 },
  answerLabel: { fontSize: 12, fontWeight: 700, color: "#818cf8", textTransform: "uppercase", letterSpacing: 0.6 },
  answerText: { fontSize: 19, fontWeight: 600, color: "#f4f4f5", margin: "0 0 18px 0", lineHeight: 1.4 },

  groundingRow: { display: "flex", gap: 10, padding: "12px 14px", background: "rgba(255,255,255,0.03)", borderRadius: 10 },
  groundingIcon: { fontSize: 15, color: "#71717a", marginTop: 1 },
  groundingLabel: { fontSize: 11, fontWeight: 600, color: "#a1a1aa", textTransform: "uppercase", marginBottom: 3 },
  groundingText: { fontSize: 13, color: "#d4d4d8", fontFamily: "'Cascadia Code', monospace" },

  pageImageWrap: { marginTop: 18, position: "relative", display: "inline-block", borderRadius: 10, overflow: "hidden" },
  pageImage: { maxWidth: "100%", display: "block" },

  historySection: { marginTop: 8 },
  historyTitle: { fontSize: 12, color: "#71717a", marginBottom: 8, fontWeight: 600, textTransform: "uppercase" },
  historyItem: {
    display: "flex", justifyContent: "space-between", alignItems: "center",
    padding: "10px 14px", background: "rgba(255,255,255,0.02)", borderRadius: 10,
    marginBottom: 6, cursor: "pointer", fontSize: 13,
  },
  historyQ: { color: "#a1a1aa" },
};
