import { useState, useEffect } from 'react'
import axios from 'axios'
import CommentThread from './components/CommentThread'
import CommentForm from './components/CommentForm'
import ReactionPicker from './components/ReactionPicker'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function App() {
  const [confession, setConfession] = useState(null)
  const [comments, setComments] = useState([])
  const [reactions, setReactions] = useState({})
  const [loading, setLoading] = useState(true)
  const [replyTo, setReplyTo] = useState(null)

  useEffect(() => {
    // Initialize Telegram WebApp
    const tg = window.Telegram.WebApp
    tg.ready()
    tg.expand()

    // Apply dark mode based on Telegram theme
    if (tg.colorScheme === 'dark') {
      document.documentElement.setAttribute('data-theme', 'dark')
    }

    // Get confession ID from URL or Telegram start parameter
    let confessionId = null
    
    // Try to get from URL query parameter first
    const params = new URLSearchParams(window.location.search)
    confessionId = params.get('confession')
    
    // If not in URL, try to get from Telegram WebApp start parameter
    if (!confessionId && tg.initDataUnsafe && tg.initDataUnsafe.start_param) {
      // Format: confession_10 -> extract 10
      const startParam = tg.initDataUnsafe.start_param
      if (startParam.startsWith('confession_')) {
        confessionId = startParam.replace('confession_', '')
      }
    }

    console.log('Confession ID:', confessionId)
    console.log('Start param:', tg.initDataUnsafe?.start_param)
    console.log('Theme:', tg.colorScheme)

    if (confessionId) {
      loadConfession(confessionId)
      loadComments(confessionId)
      loadReactions(confessionId)
    } else {
      setLoading(false)
    }
  }, [])

  const loadConfession = async (id) => {
    try {
      const response = await axios.get(`${API_URL}/confessions/${id}`)
      setConfession(response.data)
    } catch (error) {
      console.error('Failed to load confession:', error)
    }
  }

  const loadComments = async (id) => {
    try {
      const response = await axios.get(`${API_URL}/confessions/${id}/comments`)
      setComments(response.data.comments)
      setLoading(false)
    } catch (error) {
      console.error('Failed to load comments:', error)
      setLoading(false)
    }
  }

  const loadReactions = async (id) => {
    try {
      const response = await axios.get(`${API_URL}/confessions/${id}/reactions`)
      setReactions(response.data.reactions)
    } catch (error) {
      console.error('Failed to load reactions:', error)
    }
  }

  const handleReact = async (reactionType) => {
    const tg = window.Telegram.WebApp
    const initData = tg.initData

    try {
      await axios.post(
        `${API_URL}/confessions/${confession.id}/react?reaction_type=${reactionType}`,
        {},
        { headers: { Authorization: initData } }
      )
      // Reload reactions
      loadReactions(confession.id)
    } catch (error) {
      console.error('Failed to react:', error)
    }
  }

  const handleCommentSubmit = async (text, parentId = null) => {
    const tg = window.Telegram.WebApp
    const initData = tg.initData

    try {
      await axios.post(
        `${API_URL}/confessions/${confession.id}/comments`,
        { text, parent_id: parentId },
        { headers: { Authorization: initData } }
      )

      // Reload comments
      loadComments(confession.id)
      setReplyTo(null)
    } catch (error) {
      console.error('Failed to post comment:', error)
      alert('Failed to post comment')
    }
  }

  if (loading) {
    return <div className="loading">Loading...</div>
  }

  if (!confession) {
    return <div className="error">Tech confession not found. Please open from a channel post.</div>
  }

  return (
    <div className="app">
      <div className="confession-header">
        <h1>💻 Tech Confession #{confession.confession_number}</h1>
        <p className="confession-text">{confession.text}</p>
        {confession.tags && confession.tags.length > 0 && (
          <div className="tags">
            {confession.tags.map(tag => (
              <span key={tag} className="tag">#{tag}</span>
            ))}
          </div>
        )}
        
        <ReactionPicker 
          reactions={reactions}
          onReact={handleReact}
        />
      </div>

      <div className="comments-section">
        <h2>💬 Developer Comments ({comments.length})</h2>
        
        <CommentForm 
          onSubmit={(text) => handleCommentSubmit(text, replyTo)}
          replyTo={replyTo}
          onCancelReply={() => setReplyTo(null)}
        />

        <div className="comments-list">
          {comments.map(comment => (
            <CommentThread
              key={comment.id}
              comment={comment}
              onReply={setReplyTo}
            />
          ))}
        </div>
      </div>
    </div>
  )
}

export default App
