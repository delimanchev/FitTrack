import { createRoot } from 'react-dom/client';
import { createApi } from './api.js';
import { WellnessApp } from './WellnessApp.jsx';

const api = createApi(() => sessionStorage.getItem('fittrack.accessToken'));
createRoot(document.getElementById('root')).render(<WellnessApp api={api} />);
