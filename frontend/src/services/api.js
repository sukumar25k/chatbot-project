import axios from 'axios'

const API_BASE_URL = 'http://localhost:5001/api'

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
})

// Request interceptor for logging
api.interceptors.request.use(
  (config) => {
    console.log(`🚀 ${config.method?.toUpperCase()} ${config.url}`, config.data)
    return config
  },
  (error) => {
    console.error('❌ Request error:', error)
    return Promise.reject(error)
  }
)

// Response interceptor for error handling
api.interceptors.response.use(
  (response) => {
    console.log(`✅ ${response.status} ${response.config.url}`)
    return response
  },
  (error) => {
    console.error('❌ API Error:', {
      url: error.config?.url,
      status: error.response?.status,
      message: error.message,
      data: error.response?.data
    })
    
    if (error.code === 'ECONNREFUSED') {
      throw new Error('Cannot connect to the server. Please make sure the backend is running on port 5001.')
    }
    
    if (error.response?.status >= 500) {
      throw new Error('Server error. Please try again later.')
    }
    
    if (error.response?.data?.error) {
      throw new Error(error.response.data.error)
    }
    
    if (error.message.includes('Network Error')) {
      throw new Error('Network error. Please check your connection and make sure the server is running.')
    }
    
    if (error.message.includes('timeout')) {
      throw new Error('Request timeout. Please try again.')
    }
    
    throw new Error(error.message || 'An unexpected error occurred')
  }
)

export const sendMessage = async (message, conversationId = null) => {
  try {
    const payload = { 
      message: message.trim(),
      conversationId 
    }
    
    const response = await api.post('/chat', payload)
    return response.data
  } catch (error) {
    console.error('💥 Send message error:', error)
    throw new Error(error.message || 'Failed to send message. Please try again.')
  }
}

export const getConversations = async () => {
  try {
    const response = await api.get('/conversations')
    return response.data
  } catch (error) {
    console.error('💥 Get conversations error:', error)
    // Return empty array instead of throwing to allow app to continue
    return { conversations: [] }
  }
}

export const getConversationHistory = async (conversationId) => {
  try {
    const response = await api.get(`/conversation/${conversationId}`)
    return response.data
  } catch (error) {
    console.error('💥 Get conversation history error:', error)
    throw new Error(error.message || 'Failed to load conversation history')
  }
}

export const deleteConversation = async (conversationId) => {
  try {
    const response = await api.delete(`/conversation/${conversationId}`)
    return response.data
  } catch (error) {
    console.error('💥 Delete conversation error:', error)
    throw new Error(error.message || 'Failed to delete conversation')
  }
}

// Health check function
export const healthCheck = async () => {
  try {
    const response = await api.get('/health')
    return response.data
  } catch (error) {
    console.error('💥 Health check failed:', error)
    throw new Error('Backend server is not responding')
  }
}

export default api
