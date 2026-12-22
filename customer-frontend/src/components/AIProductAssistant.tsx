import { useEffect, useState } from 'react'
import { sendAIProductExplanation } from '../services/api'

type ExplanationState = 'idle' | 'loading' | 'ready' | 'fallback'

const explanations = new Map<string, string>()
const pendingExplanations = new Map<string, Promise<string>>()

function getExplanation(productId: string): Promise<string> {
  const cached = explanations.get(productId)
  if (cached) return Promise.resolve(cached)

  const pending = pendingExplanations.get(productId)
  if (pending) return pending

  const request = sendAIProductExplanation(productId)
    .then(({ message }) => {
      explanations.set(productId, message)
      return message
    })
    .finally(() => pendingExplanations.delete(productId))
  pendingExplanations.set(productId, request)
  return request
}

function productFallback(productName: string, categoryName: string, description?: string | null): string {
  const verifiedDescription = description?.trim()
  if (verifiedDescription) {
    return `${verifiedDescription} Contact OMKARA STEEL ROOFING to confirm available specifications and pricing.`
  }
  return `${productName} is listed under ${categoryName || 'roofing materials'}. Contact OMKARA STEEL ROOFING to confirm its specifications and pricing.`
}

export function AIProductAssistant({
  productId,
  productName,
  categoryName,
  description,
  active,
  onDismiss,
}: {
  productId: string
  productName: string
  categoryName: string
  description?: string | null
  active: boolean
  onDismiss: () => void
}) {
  const [open, setOpen] = useState(false)
  const [explanation, setExplanation] = useState('')
  const [state, setState] = useState<ExplanationState>('idle')
  const visible = active || open

  useEffect(() => {
    if (!visible) return
    let activeRequest = true
    const timer = window.setTimeout(() => {
      const cached = explanations.get(productId)
      if (cached) {
        setExplanation(cached)
        setState('ready')
        return
      }
      setState('loading')
      getExplanation(productId)
        .then((message) => {
          if (!activeRequest) return
          setExplanation(message)
          setState('ready')
        })
        .catch(() => {
          if (!activeRequest) return
          setExplanation(productFallback(productName, categoryName, description))
          setState('fallback')
        })
    }, 280)

    return () => {
      activeRequest = false
      window.clearTimeout(timer)
    }
  }, [visible, productId, productName, categoryName, description])

  const dismiss = () => {
    setOpen(false)
    onDismiss()
  }

  return (
    <div className="ai-product-assistant">
      <button
        type="button"
        className="ai-product-trigger"
        aria-label={`${visible ? 'Close' : 'Ask AI'} product information for ${productName}`}
        aria-expanded={visible}
        onClick={(event) => {
          event.stopPropagation()
          if (visible) dismiss()
          else setOpen(true)
        }}
      >
        <span aria-hidden="true">AI</span>
        <span>{visible ? 'Product insight' : 'Ask AI'}</span>
      </button>
      {visible ? (
        <div className="ai-product-panel" role="status" aria-live="polite">
          <div className="ai-product-panel-heading">
            <span>ROOFVERSE AI · {productName}</span>
            <button type="button" aria-label="Close AI product information" onClick={dismiss}>×</button>
          </div>
          {state === 'loading' ? (
            <p className="ai-product-loading"><span aria-hidden="true" />Checking verified product information…</p>
          ) : state === 'idle' ? (
            <p className="ai-product-loading"><span aria-hidden="true" />Preparing product information…</p>
          ) : (
            <p>{explanation}</p>
          )}
          {state === 'fallback' ? <small>Verified product details are limited while AI is unavailable.</small> : null}
        </div>
      ) : null}
    </div>
  )
}
