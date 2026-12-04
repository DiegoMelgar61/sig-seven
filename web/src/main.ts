// Arranque: crea el transporte único, la API del campus y el estado del visor, y monta la aplicación.
import { createApp } from 'vue';
import App from './App.vue';
import { ApiClient } from './core/api_client';
import { browserUrlState, useCampusCatalog } from './features/campus/application/useCampusCatalog';
import { createCampusApi } from './features/campus/data/campus_api';

const client = new ApiClient({ baseUrl: import.meta.env.VITE_API_URL });
const catalog = useCampusCatalog(createCampusApi(client), browserUrlState());

createApp(App, { catalog }).mount('#app');
void catalog.start();
