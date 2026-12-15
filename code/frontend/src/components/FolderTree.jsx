import React, { useEffect, useRef, useState } from 'react'
import { AlertCircle, ChevronDown, ChevronRight, Folder } from 'lucide-react'
import { getSourceFolders } from '../api'

const INDENT_PX = 16

function FolderNode({ sourceId, node, depth }) {
  const [expanded, setExpanded] = useState(false)
  const [loading, setLoading] = useState(false)
  const [children, setChildren] = useState(null)
  const [error, setError] = useState(null)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  const toggle = async () => {
    if (expanded) {
      setExpanded(false)
      return
    }

    setExpanded(true)
    if (children !== null || loading) return

    setLoading(true)
    setError(null)
    try {
      const data = await getSourceFolders(sourceId, node.path)
      if (!mounted.current) return
      setChildren(Array.isArray(data?.folders) ? data.folders : [])
    } catch (err) {
      if (mounted.current) setError(err.message || 'Failed to load folders')
    } finally {
      if (mounted.current) setLoading(false)
    }
  }

  const Chevron = expanded ? ChevronDown : ChevronRight

  return (
    <li>
      <button
        type="button"
        onClick={toggle}
        aria-expanded={expanded}
        className="w-full flex items-center gap-1.5 py-1.5 pr-2 rounded text-left text-sm text-slate-300 hover:bg-slate-900 transition-colors"
        style={{ paddingLeft: `${depth * INDENT_PX}px` }}
      >
        <Chevron className="w-4 h-4 text-slate-500 flex-shrink-0" />
        <Folder className="w-4 h-4 text-emerald-400 flex-shrink-0" />
        <span className="truncate">{node.name}</span>
      </button>

      {expanded && (
        <div>
          {loading && (
            <p
              className="text-slate-500 text-xs py-1"
              style={{ paddingLeft: `${depth * INDENT_PX + 28}px` }}
            >
              Loading folders…
            </p>
          )}
          {error && (
            <p
              className="flex items-center gap-1.5 text-red-400 text-xs py-1"
              style={{ paddingLeft: `${depth * INDENT_PX + 28}px` }}
            >
              <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" />
              {error}
            </p>
          )}
          {children !== null && children.length === 0 && (
            <p
              className="text-slate-600 text-xs py-1"
              style={{ paddingLeft: `${depth * INDENT_PX + 28}px` }}
            >
              No subfolders.
            </p>
          )}
          {children !== null && children.length > 0 && (
            <ul>
              {children.map((child) => (
                <FolderNode
                  key={child.path}
                  sourceId={sourceId}
                  node={child}
                  depth={depth + 1}
                />
              ))}
            </ul>
          )}
        </div>
      )}
    </li>
  )
}

function FolderTree({ sourceId }) {
  const [children, setChildren] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    setLoading(true)
    setError(null)

    getSourceFolders(sourceId)
      .then((data) => {
        if (mounted.current) {
          setChildren(Array.isArray(data?.folders) ? data.folders : [])
        }
      })
      .catch((err) => {
        if (mounted.current) setError(err.message || 'Failed to load folders')
      })
      .finally(() => {
        if (mounted.current) setLoading(false)
      })

    return () => {
      mounted.current = false
    }
  }, [sourceId])

  if (loading) {
    return <p className="text-slate-500 text-sm px-2 py-1">Loading folders…</p>
  }

  if (error) {
    return (
      <p className="flex items-center gap-1.5 text-red-400 text-sm px-2 py-1">
        <AlertCircle className="w-4 h-4 flex-shrink-0" />
        {error}
      </p>
    )
  }

  if (!children || children.length === 0) {
    return <p className="text-slate-500 text-sm px-2 py-1">No subfolders in this source.</p>
  }

  return (
    <ul className="text-sm">
      {children.map((child) => (
        <FolderNode key={child.path} sourceId={sourceId} node={child} depth={0} />
      ))}
    </ul>
  )
}

export default FolderTree
