import React, { useState } from 'react';
import { LogIn, Key, Mail, Fingerprint, UserPlus } from 'lucide-react';
import { API_BASE_URL } from '../config';

const Login = () => {
  const [isSignUp, setIsSignUp] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');


  const handleStandardAuth = async (e) => {
    e.preventDefault();
    setError('');

    const endpoint = isSignUp ? '/auth/signup' : '/auth/login';
    
    try {
      let bodyData;
      let headers = {};

      if (isSignUp) {
        bodyData = JSON.stringify({ email, password, name });
        headers['Content-Type'] = 'application/json';
      } else {
        // FastAPI OAuth2PasswordRequestForm expects form-urlencoded
        bodyData = new URLSearchParams({
          'username': email,
          'password': password
        });
        headers['Content-Type'] = 'application/x-www-form-urlencoded';
      }

      const res = await fetch(`${API_BASE_URL}${endpoint}`, {
        method: 'POST',
        headers: headers,
        body: bodyData
      });

      if (!res.ok) {
        const { detail } = await res.json();
        // 422 validation errors come back as a list of {msg}
        throw new Error(Array.isArray(detail) ? detail.map(d => d.msg).join('. ') : detail || 'Authentication failed');
      }

      const data = await res.json();
      localStorage.setItem('token', data.access_token);
      window.location.href = '/dashboard';
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh', padding: '20px' }}>
      <div className="glass-panel" style={{ width: '100%', maxWidth: '420px', padding: '48px 40px', borderRadius: '24px' }}>
        
        <div style={{ textAlign: 'center', marginBottom: '40px' }}>
          <div style={{ display: 'inline-flex', padding: '16px', background: 'rgba(127, 149, 209, 0.1)', border: '1px solid rgba(127, 149, 209, 0.3)', borderRadius: '16px', marginBottom: '20px' }}>
            <Fingerprint size={36} color="var(--primary)" />
          </div>
          <h2 className="gradient-text" style={{ fontSize: '28px', fontWeight: '700', letterSpacing: '-0.5px' }}>CX Flow</h2>
          <p style={{ color: 'var(--text-muted)', marginTop: '8px', fontSize: '15px' }}>
            {isSignUp ? 'Create your enterprise account.' : 'Sign in to your enterprise command center.'}
          </p>
        </div>

        {error && (
          <div style={{ background: 'rgba(239, 68, 68, 0.1)', color: 'var(--danger)', padding: '12px', borderRadius: '8px', marginBottom: '16px', fontSize: '14px', textAlign: 'center' }}>
            {error}
          </div>
        )}

        <form onSubmit={handleStandardAuth} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {isSignUp && (
            <div>
              <label style={{ display: 'block', marginBottom: '8px', fontSize: '14px', color: 'var(--text-muted)' }}>Full Name</label>
              <div style={{ position: 'relative' }}>
                <input type="text" className="input-field" placeholder="Jane Doe" required onChange={(e) => setName(e.target.value)} />
              </div>
            </div>
          )}
          
          <div>
            <label style={{ display: 'block', marginBottom: '8px', fontSize: '14px', color: 'var(--text-muted)' }}>Email Address</label>
            <div style={{ position: 'relative' }}>
              <Mail size={18} style={{ position: 'absolute', left: '12px', top: '14px', color: 'var(--text-muted)' }} />
              <input type="email" className="input-field" style={{ paddingLeft: '40px' }} placeholder="agent@company.com" required onChange={(e) => setEmail(e.target.value)} />
            </div>
          </div>
          
          <div>
            <label style={{ display: 'block', marginBottom: '8px', fontSize: '14px', color: 'var(--text-muted)' }}>Password</label>
            <div style={{ position: 'relative' }}>
              <Key size={18} style={{ position: 'absolute', left: '12px', top: '14px', color: 'var(--text-muted)' }} />
              <input type="password" className="input-field" style={{ paddingLeft: '40px' }} placeholder="••••••••" required minLength={isSignUp ? 8 : undefined} onChange={(e) => setPassword(e.target.value)} />
            </div>
          </div>

          <button type="submit" className="btn" style={{ width: '100%', marginTop: '8px' }}>
            {isSignUp ? <><UserPlus size={18} /> Sign Up</> : <><LogIn size={18} /> Sign In</>}
          </button>
        </form>

        <div style={{ textAlign: 'center', marginTop: '16px' }}>
          <span style={{ fontSize: '14px', color: 'var(--text-muted)' }}>
            {isSignUp ? "Already have an account?" : "Don't have an account?"}{' '}
          </span>
          <button 
            type="button" 
            onClick={() => { setIsSignUp(!isSignUp); setError(''); }}
            style={{ background: 'none', border: 'none', color: 'var(--primary)', cursor: 'pointer', fontWeight: '500' }}
          >
            {isSignUp ? 'Sign In' : 'Sign Up'}
          </button>
        </div>

      </div>
    </div>
  );
};

export default Login;
