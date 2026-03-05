import { useState } from 'react';
import Layout from './components/Layout';
import FloorMap from './components/FloorMap';
import HealthDashboard from './components/HealthDashboard';
import AlertPanel from './components/AlertPanel';
import ChatInterface from './components/ChatInterface';
import RecoveryPlan from './components/RecoveryPlan';

export type ViewType = 'floor-map' | 'dashboard' | 'alerts' | 'chat' | 'plans';

export default function App() {
  const [currentView, setCurrentView] = useState<ViewType>('floor-map');

  const renderView = () => {
    switch (currentView) {
      case 'floor-map':
        return <FloorMap />;
      case 'dashboard':
        return <HealthDashboard />;
      case 'alerts':
        return <AlertPanel />;
      case 'chat':
        return <ChatInterface />;
      case 'plans':
        return <RecoveryPlan />;
      default:
        return <FloorMap />;
    }
  };

  return (
    <Layout currentView={currentView} onViewChange={setCurrentView}>
      {renderView()}
    </Layout>
  );
}
