import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import './index.css'
import { apiEndpoints } from './services/apiEndpoints';

apiEndpoints.loadEndpoints().then(() => {
    createRoot(document.getElementById("root")!).render(<App />);
}).catch(error => {
    console.error("Failed to initialize application:", error);
    const root = document.getElementById("root");
    if (root) {
        root.innerHTML = `
            <div style="font-family: sans-serif; text-align: center; padding: 4rem;">
                <h1>Application Error</h1>
                <p>Could not load critical configuration from the server. Please try again later.</p>
            </div>
        `;
    }
});

