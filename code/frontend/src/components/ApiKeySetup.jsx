import React, { useState } from 'react'
import { Key, Database, AlertCircle } from 'lucide-react'
import { setApiKey, validateKey } from '../api'

function ApiKeySetup({ onKeySet }) {
  const [apiKey, setApiKeyInput] = useState('')
  const [error, setError] = useState('')
  const [validating, setValidating] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    
    if (!apiKey.trim()) {
      setError('API key is required')
      return
    }

    setValidating(true)
    setError('')

    try {
      const isValid = await validateKey(apiKey.trim())
      if (!isValid) {
        setError('Invalid API key. Please check your key and try again.')
        setValidating(false)
        return
      }
    } catch (err) {
      setError('Could not reach the server. Is MetaDatarr running?')
      setValidating(false)
      return
    }

    setApiKey(apiKey.trim())
    onKeySet()
  }

  return (
    <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
      <div className="max-w-md w-full">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-emerald-500 rounded-full mb-4">
            <Database className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-3xl font-bold text-slate-100 mb-2">MetaDatarr</h1>
          <p className="text-slate-400">Enter your MetaDatarr API key to continue</p>
        </div>

        <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
          <form onSubmit={handleSubmit}>
            <div className="mb-4">
              <label className="block text-sm font-medium text-slate-300 mb-2">
                MetaDatarr API Key
              </label>
              <div className="relative">
                <Key className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
                <input
                  type="password"
                  value={apiKey}
                  onChange={(e) => {
                    setApiKeyInput(e.target.value)
                    setError('')
                  }}
                  placeholder="Enter your API key"
                  autoComplete="off"
                  spellCheck="false"
                  className="w-full pl-11 pr-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                />
              </div>
              {error && (
                <div className="flex items-center gap-2 mt-2 text-red-400 text-sm">
                  <AlertCircle className="w-4 h-4" />
                  {error}
                </div>
              )}
            </div>

            <button
              type="submit"
              disabled={validating}
              className="w-full py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
            >
              {validating ? 'Validating...' : 'Continue'}
            </button>
          </form>

          <div className="mt-6 p-4 bg-slate-900 rounded-lg border border-slate-700">
            <p className="text-slate-400 text-sm mb-2">
              <strong className="text-slate-300">First time setup?</strong>
            </p>
            <p className="text-slate-500 text-xs">
              Your MetaDatarr API key can be found in the backend container logs on first startup, 
              or generated from the Settings page after logging in.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}

export default ApiKeySetup
