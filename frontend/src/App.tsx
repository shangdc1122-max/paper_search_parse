/**
 * Main Application
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Routes, Route, Link, useLocation } from 'react-router-dom';
import { Layout, Menu } from 'antd';
import { HomeOutlined, AppstoreOutlined } from '@ant-design/icons';
import { Home } from './pages/Home';
import { Subscriptions } from './pages/Subscriptions';

const { Header, Content } = Layout;

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

function AppContent() {
  const location = useLocation();
  const currentPath = location.pathname;

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header style={{ position: 'sticky', top: 0, zIndex: 1, width: '100%', background: '#001529' }}>
        <Menu
          theme="dark"
          mode="horizontal"
          selectedKeys={[currentPath === '/subscriptions' ? 'subscriptions' : 'home']}
          items={[
            {
              key: 'home',
              icon: <HomeOutlined />,
              label: <Link to="/">Paper Search</Link>,
            },
            {
              key: 'subscriptions',
              icon: <AppstoreOutlined />,
              label: <Link to="/subscriptions">Subscription Management</Link>,
            },
          ]}
        />
      </Header>
      <Content>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/subscriptions" element={<Subscriptions />} />
        </Routes>
      </Content>
    </Layout>
  );
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppContent />
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
