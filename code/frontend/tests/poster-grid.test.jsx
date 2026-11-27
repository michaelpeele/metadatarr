import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import MatchesPage from '../src/pages/MatchesPage'
import PosterGrid from '../src/components/PosterGrid'

const pathOf = (input) => new URL(String(input), 'http://localhost').pathname
const hasRequest = (predicate) => global.fetch.mock.calls.some(([input, init]) => {
  const url = new URL(String(input), 'http://localhost')
  return predicate(url, init?.method || 'GET', init)
})

const item = (overrides = {}) => ({
  id: 'Alpha (2020)',
  title: 'Alpha',
  folder_path: 'Alpha (2020)',
  year: 2020,
  matched: true,
  match_id: 10,
  tmdb_id: 101,
  media_type: 'movie',
  ...overrides,
})

const itemsResponse = (items) => ({
  items,
  total_items: items.length,
  matched_count: items.filter((entry) => entry.matched).length,
  unmatched_count: items.filter((entry) => !entry.matched).length,
})

describe('poster grid and match flow', () => {
  it('sends source, type, and filter selections to the API', async () => {
    const pool = [
      item(),
      item({ id: 'Beta 2021', title: 'Beta', folder_path: 'Beta 2021', year: 2021, matched: false, match_id: null, tmdb_id: null }),
      item({ id: 'Series Prime', title: 'Series Prime', folder_path: 'Series Prime', year: 2022, media_type: 'tv' }),
      item({ id: 'Gamma', title: 'Gamma', folder_path: 'Gamma', year: 2019 }),
    ]

    global.fetch.mockImplementation(async (input) => {
      const url = new URL(String(input), 'http://localhost')
      if (url.pathname === '/api/v1/sources') {
        return globalThis.jsonResponse([
          { id: 1, name: 'Movie Source', source_type: 'manual' },
          { id: 2, name: 'Other Source', source_type: 'manual' },
        ])
      }
      if (url.pathname === '/api/v1/matches') {
        return globalThis.jsonResponse([])
      }
      if (url.pathname.match(/^\/api\/v1\/sources\/\d+\/items$/)) {
        const sourceId = Number(url.pathname.split('/')[4])
        const mediaType = url.searchParams.get('media_type')
        const filter = url.searchParams.get('filter')
        let items = pool.filter((entry) => sourceId === 1 || entry.title === 'Gamma')
        items = items.filter((entry) => mediaType === 'all' || entry.media_type === mediaType)
        if (filter === 'matched') items = items.filter((entry) => entry.matched)
        if (filter === 'unmatched') items = items.filter((entry) => !entry.matched)
        return globalThis.jsonResponse(itemsResponse(items))
      }
      return globalThis.jsonResponse({})
    })

    render(<MatchesPage />)
    expect((await screen.findAllByText('Alpha'))[0]).toBeTruthy()
    expect((await screen.findAllByText('Beta'))[0]).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Matched' }))
    await waitFor(() => {
      expect(hasRequest((url) => url.searchParams.get('filter') === 'matched')).toBe(true)
    })
    expect(hasRequest((url) => url.pathname === '/api/v1/sources/1/items')).toBe(true)

    fireEvent.click(screen.getByRole('button', { name: 'TV Shows' }))
    await waitFor(() => {
      expect(
        hasRequest(
          (url) =>
            url.searchParams.get('media_type') === 'tv' &&
            url.searchParams.get('filter') === 'matched',
        ),
      ).toBe(true)
    })

    fireEvent.change(screen.getByRole('combobox'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Movies' }))
    await waitFor(() => {
      expect(
        hasRequest(
          (url) =>
            url.pathname === '/api/v1/sources/2/items' &&
            url.searchParams.get('media_type') === 'movie',
        ),
      ).toBe(true)
    })
  })

  it('unmatches an item, deletes the match, and reloads the grid', async () => {
    let matched = true
    global.fetch.mockImplementation(async (input, init = {}) => {
      const url = new URL(String(input), 'http://localhost')
      if (
        url.pathname === '/api/v1/sources/1/items' &&
        url.searchParams.get('filter') === 'matched'
      ) {
        return globalThis.jsonResponse(itemsResponse(matched ? [item()] : []))
      }
      if (url.pathname === '/api/v1/matches/10' && init.method === 'DELETE') {
        matched = false
        return globalThis.jsonResponse(null, 204)
      }
      return globalThis.jsonResponse({})
    })

    render(<PosterGrid sourceId={1} mediaType="movie" filter="matched" />)
    expect((await screen.findAllByText('Alpha'))[0]).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Unmatch' }))
    expect(window.confirm).toHaveBeenCalledWith('Unmatch "Alpha"?')

    expect(await screen.findByText('No Matched Items')).toBeTruthy()
    expect(
      global.fetch.mock.calls.some(
        ([input, init]) =>
          pathOf(input) === '/api/v1/matches/10' && init?.method === 'DELETE',
      ),
    ).toBe(true)
  })

  it('shows an error with a working retry action', async () => {
    let attempts = 0
    global.fetch.mockImplementation(async () => {
      attempts += 1
      if (attempts === 1) {
        return globalThis.jsonResponse({ detail: 'boom' }, 500)
      }
      return globalThis.jsonResponse(itemsResponse([item()]))
    })

    render(<PosterGrid sourceId={1} mediaType="movie" filter="all" />)
    expect(await screen.findByText('Error Loading Items')).toBeTruthy()
    expect(screen.getByText('boom')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect((await screen.findAllByText('Alpha'))[0]).toBeTruthy()
  })

  it('opens candidates from an unmatched poster and creates a match', async () => {
    let matched = false
    let createdBody = null

    global.fetch.mockImplementation(async (input, init = {}) => {
      const url = new URL(String(input), 'http://localhost')
      if (url.pathname.match(/^\/api\/v1\/sources\/\d+\/items$/)) {
        const unmatched = item({
          matched: false,
          match_id: null,
          tmdb_id: null,
        })
        return globalThis.jsonResponse(itemsResponse(matched ? [item()] : [unmatched]))
      }
      if (url.pathname === '/api/v1/matches/search') {
        return globalThis.jsonResponse({
          candidates: [
            {
              tmdb_id: 202,
              title: 'Candidate Title',
              release_date: '2020-01-01',
              vote_average: 7.5,
              vote_count: 100,
              media_type: 'movie',
            },
          ],
          total_results: 1,
        })
      }
      if (url.pathname === '/api/v1/matches' && init.method === 'POST') {
        createdBody = JSON.parse(init.body)
        matched = true
        return globalThis.jsonResponse({ ...createdBody, id: 99 }, 201)
      }
      return globalThis.jsonResponse({})
    })

    render(<PosterGrid sourceId={1} mediaType="movie" filter="all" />)
    fireEvent.click(await screen.findByRole('button', { name: /Click to match/ }))

    fireEvent.click(await screen.findByText('Candidate Title'))
    expect(screen.getByText('Ready to confirm match')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Confirm Match' }))
    await waitFor(() => {
      expect(
        global.fetch.mock.calls.some(
          ([input, init]) =>
            pathOf(input) === '/api/v1/matches' && init?.method === 'POST',
        ),
      ).toBe(true)
    })
    expect(createdBody).toMatchObject({
      source_id: 1,
      media_type: 'movie',
      local_title: 'Alpha',
      local_folder_path: 'Alpha (2020)',
      tmdb_id: 202,
    })
    expect(await screen.findByText('Matched')).toBeTruthy()
  })
})
