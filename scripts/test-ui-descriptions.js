import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const readSrc = (relative) => readFileSync(new URL(`../code/frontend/src/${relative}`, import.meta.url), 'utf8')

const setup = readSrc('components/ApiKeySetup.jsx')
const settings = readSrc('pages/SettingsPage.jsx')
const matchesPage = readSrc('pages/MatchesPage.jsx')
const poster = readSrc('components/PosterGrid.jsx')

assert.match(setup, /MetaDatarr API Key/)
assert.match(setup, /Enter your MetaDatarr API key to continue/)
assert.match(setup, /Invalid API key\. Please check your key and try again\./)
assert.match(settings, /MetaDatarr API Key/)
assert.match(settings, /Authorization: Bearer/)
assert.match(settings, /Generate New Key/)
assert.match(settings, /Generate API Key/)
assert.match(settings, /TMDB Configuration/)
assert.match(settings, /TMDB API Key/)
assert.match(settings, /TMDB \(The Movie Database\) API key/)
assert.doesNotMatch(matchesPage, /alert\(/)
assert.doesNotMatch(poster, /alert\('Failed to load/)
assert.match(poster, /Retry/)

console.log('ui description tests passed')
