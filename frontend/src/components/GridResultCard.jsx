import { useState } from 'react'

function parseRejection(data) {
  const rej = data?.rejection_details || {}
  const msg = typeof data?.message === 'string' ? data.message : ''
  let title = rej.title || data?.title || ''
  let filename = rej.filename || data?.filename || data?.document?.filename || data?.document_metadata?.filename || 'Uploaded File'
  let reason = rej.reason || rej.why || ''
  let technicalDetail = rej.technical_detail || ''
  let supported = rej.supported_formats || ''
  let howToFix = rej.how_to_fix || ''

  if (msg.includes('•') || (!reason && msg.includes('File Not Accepted'))) {
    const parts = msg.split(/\s*•\s*/)
    parts.forEach((p, idx) => {
      const part = p.trim()
      if (idx === 0 && !title) {
        title = part
      } else if (part.toLowerCase().startsWith('file:') && !filename) {
        filename = part.substring(part.indexOf(':') + 1).trim()
      } else if (part.toLowerCase().includes('why it was not accepted:') && !reason) {
        reason = part.substring(part.indexOf(':') + 1).trim()
      } else if (part.toLowerCase().includes('technical details:') && !technicalDetail) {
        technicalDetail = part.substring(part.indexOf(':') + 1).trim()
      } else if (part.toLowerCase().includes('supported formats') && !supported) {
        supported = part.substring(part.indexOf(':') + 1).trim()
      } else if (part.toLowerCase().includes('how to fix') && !howToFix) {
        howToFix = part.substring(part.indexOf(':') + 1).trim()
      }
    })
  }
  if (!title) title = 'File Not Accepted'
    const isSecurity = /credential|secret|access key|password|token/i.test(title + ' ' + reason);
  let reasonLabel = isSecurity ? 'Security & Policy Violation' : 'Reason for Rejection';
  const isFormatIssue = /format|extension|unsupported|binary|unreadable|corrupt|container|mime/i.test(title + ' ' + reason + ' ' + technicalDetail) && !isSecurity && !/empty|blank/i.test(title + ' ' + reason);
  return { title, filename, reason, reasonLabel, technicalDetail, supported: isFormatIssue ? supported : '', howToFix }
}


function GuardrailAlertCard({ data, guardrails }) {
  const rd = data?.rejection_details || {};
  const g = guardrails || data?.guardrails || data?.guardrail_details?.guardrails || {};
  const action = g.action || '';
  const defaultTitle = action === 'BLOCKED_PROMPT_INJECTION'
    ? 'Prompt Injection Detected'
    : action === 'BLOCKED_SENSITIVE_CREDENTIALS'
      ? 'Sensitive Credentials Detected'
      : action === 'BLOCKED_UNWANTED_CONTENT'
        ? 'Unsafe Request Blocked'
        : 'Security Policy Violation';
  const rawTitle = rd.title || defaultTitle;
  const fname = rd.filename || data?.document?.filename || data?.document_metadata?.filename || '';
  const isFileRejection = Boolean(fname || rd.title || data?.rejected);
  const pillLabel = isFileRejection ? 'FILE REJECTED' : 'REQUEST BLOCKED';
  const rawReason = rd.reason || data?.message || 'This request could not be processed due to security policy.';
  const reason = String(rawReason)
    .replace(/^(?:Security(?:\s*&\s*Credential)?|AI Safety)\s+Guardrail\s+Block:\s*/i, '')
    .replace(/^File Not Accepted\s*[—–-]\s*/i, '')
    .trim();
  const isSecurity = /credential|secret|access key|password|token|injection|malware|antivirus|virus|zip|traversal|policy|guardrail/i.test(rawTitle + ' ' + reason);
  const reasonLabel = isSecurity ? 'SECURITY & POLICY VIOLATION' : 'REASON FOR REJECTION';
  const technicalDetail = rd.technical_detail || rd.technical_details || '';
  const defaultFix = action === 'BLOCKED_PROMPT_INJECTION'
    ? 'Remove embedded system instructions, hidden overrides, or encoded prompt directives and submit a clean request.'
    : action === 'BLOCKED_SENSITIVE_CREDENTIALS'
      ? 'Remove live API keys, private keys, or cloud credentials before submitting.'
      : action === 'BLOCKED_UNWANTED_CONTENT'
        ? 'Rephrase your request to focus on legitimate business document analysis or communication.'
        : '';
  const fix = rd.how_to_fix || defaultFix;
  const sizeBytes = rd.size_bytes ?? data?.document?.size ?? data?.document_metadata?.size_bytes;
  const sizeLabel = typeof sizeBytes === 'number'
    ? (sizeBytes < 1024 ? `${sizeBytes} B` : sizeBytes < 1048576 ? `${(sizeBytes / 1024).toFixed(1)} KB` : `${(sizeBytes / 1048576).toFixed(2)} MB`)
    : '';

  return (
    <div style={{
      background: 'linear-gradient(180deg, rgba(32, 10, 16, 0.96) 0%, rgba(18, 5, 9, 0.98) 100%)',
      border: '1.5px solid rgba(239, 68, 68, 0.65)',
      borderRadius: '16px',
      padding: '20px 22px',
      display: 'flex',
      flexDirection: 'column',
      gap: '16px',
      boxShadow: '0 12px 40px rgba(239, 68, 68, 0.18), inset 0 1px 0 rgba(255, 255, 255, 0.08)',
      width: '100%',
      boxSizing: 'border-box',
      color: '#f1f5f9',
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        flexWrap: 'wrap',
        gap: '12px',
        paddingBottom: '14px',
        borderBottom: '1px solid rgba(239, 68, 68, 0.25)',
      }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <div style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
            width: 'fit-content',
            padding: '4px 12px',
            borderRadius: '999px',
            fontSize: '11px',
            fontWeight: 800,
            letterSpacing: '0.8px',
            background: '#ef4444',
            color: '#ffffff',
            textTransform: 'uppercase',
            boxShadow: '0 0 14px rgba(239, 68, 68, 0.55)',
          }}>
            <span style={{
              width: '7px',
              height: '7px',
              borderRadius: '50%',
              background: '#ffffff',
              boxShadow: '0 0 6px #ffffff',
              display: 'inline-block',
            }} />
            <span>{pillLabel}</span>
          </div>
          <h4 style={{
            margin: 0,
            fontSize: '15px',
            fontWeight: 700,
            color: '#fca5a5',
            letterSpacing: '0.2px',
          }}>
            {rawTitle}
          </h4>
        </div>

        <div style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: '8px',
          fontSize: '12px',
          color: '#f1f5f9',
          background: 'rgba(0, 0, 0, 0.45)',
          border: '1px solid rgba(239, 68, 68, 0.35)',
          padding: '5px 12px',
          borderRadius: '8px',
          fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
        }}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="15" height="15" aria-hidden="true">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
          </svg>
          <span>{fname || 'Submitted Input'}{sizeLabel ? ` (${sizeLabel})` : ''}</span>
          <span style={{
            fontSize: '10px',
            fontWeight: 800,
            color: '#ffffff',
            background: '#ef4444',
            padding: '2px 6px',
            borderRadius: '4px',
            letterSpacing: '0.5px',
          }}>
            BLOCKED
          </span>
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <span style={{
            fontSize: '11px',
            fontWeight: 750,
            color: '#f87171',
            letterSpacing: '0.7px',
            textTransform: 'uppercase',
          }}>
            {reasonLabel}
          </span>
          <p style={{ margin: 0, fontSize: '13.5px', lineHeight: 1.55, color: '#f1f5f9' }}>
            {reason}
          </p>
        </div>

        {technicalDetail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            <span style={{
              fontSize: '11px',
              fontWeight: 750,
              color: '#f87171',
              letterSpacing: '0.7px',
              textTransform: 'uppercase',
            }}>
              TECHNICAL DETAILS
            </span>
            <p style={{
              margin: 0,
              fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
              fontSize: '12px',
              color: '#fca5a5',
              background: 'rgba(0, 0, 0, 0.4)',
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid rgba(239, 68, 68, 0.25)',
            }}>
              {technicalDetail}
            </p>
          </div>
        )}

        {fix && (
          <div style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '4px',
            background: 'rgba(7, 140, 255, 0.08)',
            border: '1px solid rgba(7, 140, 255, 0.22)',
            padding: '10px 14px',
            borderRadius: '8px',
          }}>
            <span style={{
              fontSize: '11px',
              fontWeight: 750,
              color: '#38bdf8',
              letterSpacing: '0.7px',
              textTransform: 'uppercase',
            }}>
              HOW TO FIX &amp; RE-UPLOAD
            </span>
            <p style={{ margin: 0, fontSize: '13.5px', lineHeight: 1.55, color: '#f1f5f9' }}>
              {fix}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

function _InnerGridResultCard({ data, result, guardrails: propGuardrails, onOpenDoc }) {
  const [copiedPayload, setCopiedPayload] = useState(false)
  const [activeTab, setActiveTab] = useState('components') // 'components' | 'schema' | 'recommendations'

  const activeData = data || result
  if (!activeData) return null
  const guardrails = propGuardrails || activeData?.guardrails || {}
  const traceId = activeData?.trace_id || guardrails?.trace_id || ''

  // 1. Structured File Rejection Card
  if (activeData.rejected || activeData.rejection_details || (typeof activeData.message === 'string' && activeData.message.includes('File Not Accepted'))) {
    const rej = parseRejection(activeData)
    const title = rej.title
    const filename = rej.filename
    const reason = rej.reason
    const technicalDetail = rej.technicalDetail
    const supported = rej.supported
    const howToFix = rej.howToFix

    return (
      <div className="gridRejectionCard">
        <div className="gridRejectionHeader">
          <div className="gridRejectionBadge">
            <span>⚠️</span>
            <span>{title}</span>
          </div>
          <span className="gridRejectionFile">
            📄 {filename} {rej.detected_type ? `(${rej.detected_type})` : ''}
          </span>
        </div>

        <div className="gridRejectionBody">
          {reason && (
            <div className="rejectionSection">
              <span className="rejectionLabel">{rej.reasonLabel || 'Reason for Rejection'}</span>
              <p className="rejectionValue">{reason}</p>
            </div>
          )}

          {technicalDetail && (
            <div className="rejectionSection">
              <span className="rejectionLabel">Technical Details</span>
              <p className="rejectionValue mono">{technicalDetail}</p>
            </div>
          )}

          {supported && (
            <div className="rejectionSection">
              <span className="rejectionLabel">Supported Formats for GRID</span>
              <p className="rejectionValue">{supported}</p>
            </div>
          )}

          {howToFix && (
            <div className="rejectionSection fixSection">
              <span className="rejectionLabel">How to Fix & Re-upload</span>
              <p className="rejectionValue">{howToFix}</p>
            </div>
          )}

          {!reason && (
            <div style={{ whiteSpace: 'pre-wrap', lineHeight: 1.6, fontSize: '13.5px', color: '#e2e8f0' }}>
              {activeData.message}
            </div>
          )}
        </div>
      </div>
    )
  }

  // 2. Fallback to plain conversational response if chat
  if (activeData.type === 'chat' || (!activeData.model_readiness && activeData.message)) {
    return (
      <div className="gridChatReply">
        {guardrails?.status === 'BLOCKED' && (
          <div style={{ marginBottom: '12px' }}>
            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                padding: '4px 12px',
                borderRadius: '999px',
                fontSize: '11.5px',
                fontWeight: 700,
                background: 'rgba(239, 68, 68, 0.22)',
                color: '#f87171',
                border: '1px solid rgba(239, 68, 68, 0.65)'
              }}
            >
              <span>🛡️</span>
              <span>Guardrails: Blocked ({guardrails.triggered_rule || guardrails.rejection_reason || 'Policy Violation'})</span>
            </span>
          </div>
        )}
        <div style={{ whiteSpace: 'pre-wrap', lineHeight: 1.65, fontSize: '14.5px', color: '#f0f7ff' }}>{activeData.message}</div>
      </div>
    )
  }

  const mr = activeData.model_readiness || {}
  const metrics = activeData.metrics || {}
  const contentTypes = Array.isArray(activeData.content_types) ? activeData.content_types : []
  const schemaPayload = activeData.schema_payload || {}
  const recommendations = Array.isArray(activeData.recommendations) ? activeData.recommendations : []

  const score = typeof mr.score === 'number' ? mr.score : 85
  const status = mr.status || (score >= 85 ? 'OPTIMAL_GRAPH' : score < 50 ? 'MONOLITHIC_DETECTED' : 'COMPONENTS_DEFINED')

  const statusConfig = {
    OPTIMAL_GRAPH: {
      label: 'OPTIMAL COMPONENT GRAPH',
      icon: '✓',
      badgeClass: 'statusOptimal',
      color: '#078cff'
    },
    COMPONENTS_DEFINED: {
      label: 'COMPONENTS DEFINED',
      icon: '⚡',
      badgeClass: 'statusWarn',
      color: '#facc15'
    },
    MONOLITHIC_DETECTED: {
      label: 'MONOLITHIC DETECTED',
      icon: '⛔',
      badgeClass: 'statusDanger',
      color: '#ff5c5c'
    }
  }[status] || {
    label: 'MODEL ARCHITECTED',
    icon: 'ℹ',
    badgeClass: 'statusOptimal',
    color: '#078cff'
  }

  function handleCopyPayload() {
    const text = JSON.stringify(schemaPayload, null, 2)
    navigator.clipboard.writeText(text).then(() => {
      setCopiedPayload(true)
      setTimeout(() => setCopiedPayload(false), 2000)
    })
  }

  return (
    <div className="gridResultCard">
      {/* 0. GUARDRAILS STATUS BAR & TOP-RIGHT TRACE ID */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '12px',
          marginBottom: '14px',
          width: '100%'
        }}
      >
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
            padding: '4px 12px',
            borderRadius: '999px',
            fontSize: '11.5px',
            fontWeight: 700,
            background: guardrails?.status === 'BLOCKED'
              ? 'rgba(239, 68, 68, 0.22)'
              : guardrails?.status === 'REDACTED'
              ? 'rgba(52, 211, 153, 0.16)'
              : 'rgba(52, 211, 153, 0.16)',
            color: guardrails?.status === 'BLOCKED'
              ? '#f87171'
              : guardrails?.status === 'REDACTED'
              ? '#34d399'
              : '#34d399',
            border: guardrails?.status === 'BLOCKED'
              ? '1px solid rgba(239, 68, 68, 0.65)'
              : guardrails?.status === 'REDACTED'
              ? '1px solid rgba(52, 211, 153, 0.45)'
              : '1px solid rgba(52, 211, 153, 0.45)'
          }}
        >
          <span>🛡️</span>
          <span>
            {guardrails?.status === 'BLOCKED'
              ? `Guardrails: Blocked (${guardrails.triggered_rule || guardrails.rejection_reason || 'Policy Violation'})`
              : guardrails?.status === 'REDACTED'
              ? `Guardrails: ${guardrails.redacted_count || 1} Secret(s) Sanitized`
              : 'Guardrails: Passed · Verified Safe'}
          </span>
        </span>

        {traceId && (
          <span
            style={{
              fontSize: '11px',
              fontFamily: 'ui-monospace, "JetBrains Mono", Menlo, Consolas, monospace',
              fontWeight: 600,
              color: '#38bdf8',
              letterSpacing: '0.6px',
              padding: '3px 9px',
              borderRadius: '6px',
              background: 'rgba(7, 140, 255, 0.08)',
              border: '1px solid rgba(7, 140, 255, 0.24)',
              marginLeft: 'auto',
              flexShrink: 0
            }}
            title="Verification Trace Code"
          >
            {traceId}
          </span>
        )}
      </div>


      {/* Header: Architecture Score & Assessment */}
      <div className="gridScoreHeader">
        <div className="gridScoreBadgeWrap">
          <span className={`gridStatusBadge ${statusConfig.badgeClass}`}>
            <span className="badgeDot" />
            {statusConfig.icon} {statusConfig.label}
          </span>
          <div className="gridScoreNumberWrap">
            <span className="gridScoreNumber" style={{ color: statusConfig.color }}>{score}</span>
            <span className="gridScoreMax">/ 100</span>
          </div>
        </div>

        <div className="gridScoreBarBg">
          <div
            className="gridScoreBarFill"
            style={{
              width: `${Math.min(100, Math.max(0, score))}%`,
              backgroundColor: statusConfig.color
            }}
          />
        </div>

        {mr.summary && (
          <p className="gridSummaryText">{mr.summary}</p>
        )}
      </div>

      {/* Sleek Findings Ribbon (Zero bulky boxes!) */}
      <div className="gridMetricsStrip">
        <div className="gridMetricPill">
          <div className="gridMetricLeft">
            <span className="metricDot types" />
            <span className="metricLabel">Content Types</span>
          </div>
          <b className="metricCount types">
            {metrics.content_types_count || contentTypes.length || 0}
          </b>
        </div>

        <div className="gridMetricPill">
          <div className="gridMetricLeft">
            <span className="metricDot comp" />
            <span className="metricLabel">Atomic Components</span>
          </div>
          <b className="metricCount comp">
            {metrics.atomic_components_count || 0}
          </b>
        </div>

        <div className="gridMetricPill">
          <div className="gridMetricLeft">
            <span className="metricDot links" />
            <span className="metricLabel">Relations</span>
          </div>
          <b className="metricCount links">
            {metrics.relational_links_count || 0}
          </b>
        </div>

        <div className="gridMetricPill full">
          <div className="gridMetricLeft">
            <span className="metricDot tier" />
            <span className="metricLabel">Reusability</span>
          </div>
          <span className="metricTierText">
            {metrics.reusability_tier || 'Atomic Design'}
          </span>
        </div>
      </div>

      {/* Workspace Tabs */}
      <div className="gridCardTabs">
        <button
          type="button"
          className={`gridTabBtn${activeTab === 'components' ? ' on' : ''}`}
          onClick={() => setActiveTab('components')}
        >
          Component Graph ({contentTypes.length})
        </button>
        <button
          type="button"
          className={`gridTabBtn${activeTab === 'schema' ? ' on' : ''}`}
          onClick={() => setActiveTab('schema')}
        >
          JSON Schema
        </button>
        <button
          type="button"
          className={`gridTabBtn${activeTab === 'recommendations' ? ' on' : ''}`}
          onClick={() => setActiveTab('recommendations')}
        >
          Architecture ({recommendations.length})
        </button>
      </div>

      {/* TAB 1: Content Types & Component Graph */}
      {activeTab === 'components' && (
        <div className="gridComponentsWrap">
          {contentTypes.length > 0 ? (
            contentTypes.map((ct, idx) => (
              <div key={idx} className="gridTypeCard">
                <div className="gridTypeHead">
                  <div className="gridTypeHeadLeft">
                    <span className="typeKindBadge">{ct.type_kind || 'Content Model'}</span>
                    <b className="typeName">{ct.name}</b>
                  </div>
                  {Array.isArray(ct.references) && ct.references.length > 0 && (
                    <div className="typeRefPill">
                      <span>Links &rarr; </span>
                      {ct.references.join(', ')}
                    </div>
                  )}
                </div>

                {ct.description && (
                  <p className="typeDesc">{ct.description}</p>
                )}

                {Array.isArray(ct.fields) && ct.fields.length > 0 && (
                  <div className="gridFieldsTableWrap">
                    <table className="gridFieldsTable">
                      <thead>
                        <tr>
                          <th>Field Label</th>
                          <th>API Key</th>
                          <th>Data Type</th>
                          <th>Constraints</th>
                          <th>Flags</th>
                        </tr>
                      </thead>
                      <tbody>
                        {ct.fields.map((f, fIdx) => (
                          <tr key={fIdx}>
                            <td className="fieldLabelCell"><b>{f.name}</b></td>
                            <td className="fieldKeyCell"><code>{f.api_key}</code></td>
                            <td className="fieldTypeCell">
                              <span className="fieldTypeTag">{f.type}</span>
                            </td>
                            <td className="fieldValidationCell">{f.validation || 'Standard'}</td>
                            <td className="fieldFlagsCell">
                              {f.required && <span className="flagTag req">Required</span>}
                              {f.localized && <span className="flagTag loc">i18n</span>}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            ))
          ) : (
            <div className="gridEmptyTab">No content types generated.</div>
          )}
        </div>
      )}

      {/* TAB 2: JSON Schema Payload */}
      {activeTab === 'schema' && (
        <div className="gridPayloadWrap">
          <div className="gridPayloadHead">
            <span className="payloadNote">Headless CMS compliant JSON Schema ready for automated CLI ingestion.</span>
            <button
              type="button"
              className="copyPayloadBtn"
              onClick={handleCopyPayload}
            >
              {copiedPayload ? '✓ Copied!' : 'Copy Schema'}
            </button>
          </div>
          <pre className="gridPayloadPre">
            <code>{JSON.stringify(schemaPayload, null, 2)}</code>
          </pre>
        </div>
      )}

      {/* TAB 3: Architecture Recommendations */}
      {activeTab === 'recommendations' && (
        <div className="gridRecsWrap">
          {recommendations.length > 0 ? (
            recommendations.map((rec, idx) => (
              <div key={idx} className="gridRecItem">
                <span className="recNumber">{idx + 1}</span>
                <p className="recText">{rec}</p>
              </div>
            ))
          ) : (
            <div className="gridEmptyTab">All components conform to atomic design guidelines.</div>
          )}
        </div>
      )}
    </div>
  )
}

export default function GridResultCard(props) {
  const g = props?.guardrails || props?.data?.guardrails || props?.data?.guardrail_details?.guardrails;
  if (props?.data?.rejected || props?.data?.rejection_details || props?.data?.guardrail_status === 'BLOCKED' || props?.data?.guardrail_details?.blocked || g?.status === 'BLOCKED') {
    return <GuardrailAlertCard data={props?.data} guardrails={g} />;
  }
  return <_InnerGridResultCard {...props} />;
}
