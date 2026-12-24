import React from 'react'; import ReactDOM from 'react-dom/client'; import {BrowserRouter} from 'react-router-dom'; import App from './App'; import './style.css';

class RootErrorBoundary extends React.Component<React.PropsWithChildren, {error:Error|null}> {
  state={error:null as Error|null};
  static getDerivedStateFromError(error:Error){return {error}}
  componentDidCatch(error:Error,info:React.ErrorInfo){console.error('TraceRoot render failure',error,info.componentStack)}
  render(){
    if(this.state.error) return <main style={{fontFamily:'system-ui',maxWidth:680,margin:'12vh auto',padding:24,color:'#1c2738'}}><h1>TraceRoot could not render this page</h1><p>The application hit a UI error. The error is shown below so the page does not fail silently.</p><pre style={{whiteSpace:'pre-wrap',background:'#f2f5f9',padding:16,borderRadius:8}}>{this.state.error.message}</pre><button onClick={()=>location.reload()} style={{padding:'9px 14px',cursor:'pointer'}}>Reload TraceRoot</button></main>;
    return this.props.children;
  }
}

const root=document.getElementById('root');
if(root) ReactDOM.createRoot(root).render(<RootErrorBoundary><React.StrictMode><BrowserRouter><App/></BrowserRouter></React.StrictMode></RootErrorBoundary>);
