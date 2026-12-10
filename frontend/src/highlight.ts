// Finds which words of a cited sentence appear in a passage, so the viewer can mark them in yellow.
// Deliberately simple: word overlap, numbers kept whole ("2,500"), short and common words ignored.

import { createElement, type ReactNode } from 'react'

const STOP = new Set(['the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'any', 'can', 'had', 'her', 'was', 'one', 'our', 'out', 'has', 'have', 'from', 'that', 'this', 'with', 'they', 'will', 'your', 'each', 'which', 'their', 'there', 'about', 'would', 'these', 'other', 'into', 'than', 'then', 'them', 'been', 'were', 'what', 'when', 'where', 'also', 'more', 'most', 'some', 'such', 'only', 'over', 'very', 'per', 'its', 'may', 'must', 'should', 'does', 'did', 'while', 'both'])

/** The sentence of an answer that carries citation [n] (the text before the chip, back to the previous sentence end). */
export function sentenceFor(answer: string, n: number): string {
  const marker = `[${n}]`
  const at = answer.indexOf(marker)
  if (at === -1) return ''
  // "…of 30 days. [1]": the full stop right before the chip ends the cited sentence, it does not start a new one
  const before = answer.slice(0, at).replace(/[\s.;:,]+$/, '')
  const start = Math.max(before.lastIndexOf('. '), before.lastIndexOf('\n'), before.lastIndexOf('; '), before.lastIndexOf('] '))
  return before.slice(start + 1).replace(/\[\d+\]/g, '').trim()
}

/** Words worth highlighting: numbers and amounts as typed, plus words of 3+ letters that are not stop words. */
export function keyTerms(sentence: string): string[] {
  const words = sentence.toLowerCase().match(/\d[\d,.:%/-]*|[a-z][a-z'-]{2,}/g) ?? []
  return Array.from(new Set(words.filter((w) => !STOP.has(w)).map((w) => w.replace(/[.,:;]+$/, ''))))
}

/** The passage with every key term wrapped in <mark>. Stems lightly so "accrues" matches "accrue". */
export function markText(text: string, terms: string[]): ReactNode[] {
  if (!terms.length) return [text]
  const stems = terms.map((t) => (/^\d/.test(t) ? t : t.replace(/(ies|es|s|ed|ing)$/, '')))
  const pattern = stems.map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).filter(Boolean).join('|')
  if (!pattern) return [text]
  const re = new RegExp(`(?<![\\w])(${pattern})[a-z]*`, 'gi')
  const out: ReactNode[] = []
  let last = 0
  let m: RegExpExecArray | null
  let key = 0
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index))
    out.push(createElement('mark', { key: key++ }, m[0]))
    last = m.index + m[0].length
    if (m[0].length === 0) re.lastIndex++
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}
