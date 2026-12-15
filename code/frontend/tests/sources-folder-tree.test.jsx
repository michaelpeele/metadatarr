import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import SourcesPage from '../src/pages/SourcesPage'

const SOURCE = {
  id: 1,
  name: 'Movies',
  source_type: 'plex',
  base_path: '/media/movies',
  is_active: true,
}

const FOLDERS = {
  '': [
    { name: 'Alpha (2020)', path: 'Alpha (2020)' },
    { name: 'TV', path: 'TV' },
  ],
  TV: [{ name: 'Season 1', path: 'TV/Season 1' }],
  'TV/Season 1': [],
  'Alpha (2020)': [],
}

const pathOf = (input) => new URL(String(input), 'http://localhost')

const installRoutes = () => {
  const folderCalls = []

  global.fetch.mockImplementation(async (input, init = {}) => {
    const url = pathOf(input)
    const method = init.method || 'GET'

    if (url.pathname === '/api/v1/sources' && method === 'GET') {
      return globalThis.jsonResponse([SOURCE])
    }
    if (url.pathname === '/api/v1/sources/1/folders' && method === 'GET') {
      const path = url.searchParams.get('path') ?? ''
      folderCalls.push(path)
      return globalThis.jsonResponse({
        source_id: SOURCE.id,
        path,
        folders: FOLDERS[path] ?? [],
      })
    }
    return globalThis.jsonResponse({})
  })

  return { folderCalls }
}

const expandSource = async () => {
  render(<SourcesPage />)
  const toggle = await screen.findByRole('button', { name: /^Movies/ })
  expect(toggle.getAttribute('aria-expanded')).toBe('false')
  fireEvent.click(toggle)
  return toggle
}

describe('sources folder tree', () => {
  it('shows the source root and loads subfolders only when expanded', async () => {
    const { folderCalls } = installRoutes()
    await expandSource()

    expect(await screen.findByText('Alpha (2020)')).toBeTruthy()
    expect(screen.getByText('TV')).toBeTruthy()
    expect(folderCalls).toEqual([''])
    expect(screen.getByText('/media/movies')).toBeTruthy()
  })

  it('expands nested folders lazily by relative path', async () => {
    const { folderCalls } = installRoutes()
    await expandSource()

    fireEvent.click(await screen.findByRole('button', { name: 'TV' }))

    expect(await screen.findByText('Season 1')).toBeTruthy()
    expect(folderCalls).toEqual(['', 'TV'])

    fireEvent.click(screen.getByRole('button', { name: 'Season 1' }))
    await waitFor(() => expect(folderCalls).toEqual(['', 'TV', 'TV/Season 1']))
    expect(await screen.findByText('No subfolders.')).toBeTruthy()
  })

  it('collapses the tree without refetching', async () => {
    const { folderCalls } = installRoutes()
    const toggle = await expandSource()

    await screen.findByText('Alpha (2020)')
    fireEvent.click(toggle)

    await waitFor(() => expect(screen.queryByText('Alpha (2020)')).toBeNull())
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(folderCalls).toEqual([''])
  })
})
