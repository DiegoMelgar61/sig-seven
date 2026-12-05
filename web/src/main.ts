// Arranque: crea el transporte único, la API del campus y el estado del visor, y monta la aplicación.
import { createApp } from 'vue';
import App from './App.vue';
import { ApiClient } from './core/api_client';
import { browserUrlState, useCampusCatalog } from './features/campus/application/useCampusCatalog';
import { useMaintenance } from './features/campus/application/useMaintenance';
import { useRelations } from './features/campus/application/useRelations';
import { useSearch } from './features/campus/application/useSearch';
import { useSelection } from './features/campus/application/useSelection';
import { createCampusApi } from './features/campus/data/campus_api';

const client = new ApiClient({ baseUrl: import.meta.env.VITE_API_URL });
const api = createCampusApi(client);
const catalog = useCampusCatalog(api, browserUrlState());
const selection = useSelection(catalog, browserUrlState('elemento'));
const relations = useRelations(api);
const search = useSearch({ api, zones: catalog.zones, active: catalog.active, index: catalog.index });
const maintenance = useMaintenance(api);

createApp(App, { catalog, selection, relations, search, maintenance }).mount('#app');
void maintenance.load();
// El elemento del enlace se valida recién cuando su predio está cargado
void catalog.start().then(selection.restoreFromUrl);
