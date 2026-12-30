import { useState, useEffect } from 'react'
import axios from 'axios'
import CommentThread from './components/CommentThread'
import CommentForm from './components/CommentForm'
import ReactionPicker from './components/ReactionPicker'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function countComments(list = []) {
  return list.reduce((sum, c) => sum + 1 + countComments(c.replies), 0)
}

function App() {
  const [confession, setConfession] = useState(null)
  const [comments, setComments] = useState([])
  const [reactions, setReactions] = useState({})
  const [loading, setLoading] = useState(true)
  const [replyTo, setReplyTo] = useState(null)

  useEffect(() => {
    const tg = window.Telegram?.WebApp
    tg?.ready()
    tg?.expand()

    if (tg?.colorScheme === 'dark') {
      document.documentElement.setAttribute('data-theme', 'dark')
    }

    const params = new URLSearchParams(window.location.search)
    let confessionId = params.get('confession')

    if (!confessionId && tg?.initDataUnsafe?.start_param?.startsWith('confession_')) {
      confessionId = tg.initDataUnsafe.start_param.replace('confession_', '')
    }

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
    const initData = window.Telegram?.WebApp?.initData || ''

    try {
      await axios.post(
        `${API_URL}/confessions/${confession.id}/react?reaction_type=${encodeURIComponent(reactionType)}`,
        {},
        { headers: { Authorization: initData } }
      )
      loadReactions(confession.id)
    } catch (error) {
      console.error('Failed to react:', error)
      alert(error.response?.data?.detail || 'Failed to update reaction')
    }
  }

  const handleCommentSubmit = async (text, parentId = null) => {
    const initData = window.Telegram?.WebApp?.initData || ''

    try {
      await axios.post(
        `${API_URL}/confessions/${confession.id}/comments`,
        { text, parent_id: parentId },
        { headers: { Authorization: initData } }
      )
      loadComments(confession.id)
      setReplyTo(null)
    } catch (error) {
      console.error('Failed to post comment:', error)
      alert(error.response?.data?.detail || 'Failed to post comment')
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
        <h2>💬 Developer Comments ({countComments(comments)})</h2>
        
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
