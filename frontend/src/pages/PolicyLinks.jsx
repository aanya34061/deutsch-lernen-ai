import React from 'react'
import { policies } from './policies'
export default function PolicyLinks({external=false}) {
  return <nav aria-label="Policies and support" className="d-flex flex-wrap gap-3 py-3">{policies.map(p=><a key={p.slug} href={p.path} target={external?'_blank':undefined} rel="noopener">{p.label}</a>)}</nav>
}
