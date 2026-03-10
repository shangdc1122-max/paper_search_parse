/**
 * Subscriptions Management Page
 * 
 * Displays and manages all subscription topics with CRUD operations.
 */
import { useState, useEffect } from 'react';
import {
  Layout,
  Card,
  Button,
  Input,
  Modal,
  Tag,
  Space,
  message,
  Popconfirm,
  Empty,
  Spin,
  Row,
  Col,
  Typography,
  notification,
  Tooltip,
} from 'antd';
import {
  PlusOutlined,
  SyncOutlined,
  EditOutlined,
  DeleteOutlined,
  SearchOutlined,
  AppstoreOutlined,
  FileTextOutlined,
  GithubOutlined,
  ClockCircleOutlined,
  CalendarOutlined,
} from '@ant-design/icons';
import { SubscriptionForm } from '../components/SubscriptionForm';
import { subscriptionsApi } from '../api/subscriptions';
import type { Subscription, CreateSubscriptionRequest, UpdateSubscriptionRequest } from '../types/api';

const { Header, Content } = Layout;
const { Title, Text } = Typography;
const { Search } = Input;

/**
 * Subscriptions Management Page Component
 */
export const Subscriptions: React.FC = () => {
  // State management
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [modalVisible, setModalVisible] = useState<boolean>(false);
  const [modalMode, setModalMode] = useState<'create' | 'edit'>('create');
  const [currentSubscription, setCurrentSubscription] = useState<Subscription | null>(null);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [syncingIds, setSyncingIds] = useState<Set<string>>(new Set());

  // Fetch subscriptions on mount
  useEffect(() => {
    fetchSubscriptions();
  }, []);

  /**
   * Fetch all subscriptions from API
   */
  const fetchSubscriptions = async () => {
    setLoading(true);
    try {
      const data = await subscriptionsApi.list();
      setSubscriptions(data);
    } catch (error) {
      message.error('Failed to load subscriptions');
      console.error('Error fetching subscriptions:', error);
    } finally {
      setLoading(false);
    }
  };

  /**
   * Open modal for creating new subscription
   */
  const handleCreate = () => {
    setModalMode('create');
    setCurrentSubscription(null);
    setModalVisible(true);
  };

  /**
   * Open modal for editing existing subscription
   */
  const handleEdit = (subscription: Subscription) => {
    setModalMode('edit');
    setCurrentSubscription(subscription);
    setModalVisible(true);
  };

  /**
   * Handle form submission (create or update)
   */
  const handleSubmit = async (data: CreateSubscriptionRequest | UpdateSubscriptionRequest) => {
    try {
      if (modalMode === 'create') {
        await subscriptionsApi.create(data as CreateSubscriptionRequest);
        message.success('✅ Subscription created successfully!');
      } else if (currentSubscription) {
        await subscriptionsApi.update(currentSubscription.id, data);
        message.success('✅ Subscription updated successfully!');
      }
      
      setModalVisible(false);
      fetchSubscriptions(); // Refresh list
    } catch (error: any) {
      const errorMsg = error.response?.data?.detail || error.message || 'Operation failed';
      message.error(`❌ ${errorMsg}`);
      console.error('Error submitting subscription:', error);
    }
  };

  /**
   * Delete a subscription
   */
  const handleDelete = async (id: string) => {
    try {
      await subscriptionsApi.delete(id);
      message.success('✅ Subscription deleted successfully!');
      setSubscriptions(subscriptions.filter(sub => sub.id !== id));
    } catch (error: any) {
      const errorMsg = error.response?.data?.detail || error.message || 'Delete failed';
      message.error(`❌ ${errorMsg}`);
      console.error('Error deleting subscription:', error);
    }
  };

  /**
   * Trigger immediate synchronization
   */
  const handleSync = async (id: string, name: string) => {
    setSyncingIds(prev => new Set(prev).add(id));
    
    try {
      const result = await subscriptionsApi.sync(id);
      
      notification.success({
        message: 'Sync Task Started',
        description: `Synchronization for "${name}" has been queued. Expected completion in ~5 minutes.`,
        duration: 5,
      });
      
      console.log('Sync job:', result.job_id, result.status);
    } catch (error: any) {
      const errorMsg = error.response?.data?.detail || error.message || 'Sync failed';
      message.error(`❌ ${errorMsg}`);
      console.error('Error triggering sync:', error);
    } finally {
      setSyncingIds(prev => {
        const newSet = new Set(prev);
        newSet.delete(id);
        return newSet;
      });
    }
  };

  /**
   * Filter subscriptions by search term
   */
  const filteredSubscriptions = subscriptions.filter(sub =>
    sub.name.toLowerCase().includes(searchTerm.toLowerCase())
  );

  /**
   * Get keywords preview (max 3 + count)
   */
  const getKeywordsPreview = (subscription: Subscription): string[] => {
    const allKeywords: string[] = [];
    
    if (subscription.sources.arxiv) {
      allKeywords.push(...subscription.sources.arxiv.keywords);
    }
    if (subscription.sources.github) {
      allKeywords.push(...subscription.sources.github.topics);
      allKeywords.push(...subscription.sources.github.keywords);
    }
    
    return allKeywords.slice(0, 3);
  };

  const getExtraKeywordsCount = (subscription: Subscription): number => {
    const allKeywords: string[] = [];
    
    if (subscription.sources.arxiv) {
      allKeywords.push(...subscription.sources.arxiv.keywords);
    }
    if (subscription.sources.github) {
      allKeywords.push(...subscription.sources.github.topics);
      allKeywords.push(...subscription.sources.github.keywords);
    }
    
    return Math.max(0, allKeywords.length - 3);
  };

  /**
   * Format date for display
   */
  const formatDate = (dateStr: string): string => {
    return new Date(dateStr).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header style={{ background: '#fff', padding: '0 24px', borderBottom: '1px solid #f0f0f0' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <Title level={3} style={{ margin: 0 }}>
            <AppstoreOutlined /> Subscription Management
          </Title>
          <Space>
            <Search
              placeholder="Search subscriptions..."
              allowClear
              style={{ width: 300 }}
              onChange={(e) => setSearchTerm(e.target.value)}
              prefix={<SearchOutlined />}
            />
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={handleCreate}
              size="large"
            >
              New Subscription
            </Button>
          </Space>
        </div>
      </Header>

      <Content style={{ padding: '24px' }}>
        {loading ? (
          <div style={{ textAlign: 'center', padding: '50px' }}>
            <Spin size="large" tip="Loading subscriptions..." />
          </div>
        ) : filteredSubscriptions.length === 0 ? (
          <Empty
            description={
              searchTerm
                ? `No subscriptions found matching "${searchTerm}"`
                : 'No subscriptions yet. Click the button above to create one.'
            }
            style={{ marginTop: '50px' }}
          />
        ) : (
          <Row gutter={[16, 16]}>
            {filteredSubscriptions.map((subscription) => (
              <Col xs={24} sm={24} md={12} lg={8} xl={6} key={subscription.id}>
                <Card
                  hoverable
                  actions={[
                    <Tooltip title="Sync Now">
                      <Button
                        type="text"
                        icon={<SyncOutlined spin={syncingIds.has(subscription.id)} />}
                        onClick={() => handleSync(subscription.id, subscription.name)}
                        loading={syncingIds.has(subscription.id)}
                      >
                        Sync
                      </Button>
                    </Tooltip>,
                    <Tooltip title="Edit">
                      <Button
                        type="text"
                        icon={<EditOutlined />}
                        onClick={() => handleEdit(subscription)}
                      >
                        Edit
                      </Button>
                    </Tooltip>,
                    <Popconfirm
                      title="Delete Subscription"
                      description={`Are you sure you want to delete "${subscription.name}"?`}
                      onConfirm={() => handleDelete(subscription.id)}
                      okText="Yes, Delete"
                      cancelText="Cancel"
                      okButtonProps={{ danger: true }}
                    >
                      <Tooltip title="Delete">
                        <Button type="text" danger icon={<DeleteOutlined />}>
                          Delete
                        </Button>
                      </Tooltip>
                    </Popconfirm>,
                  ]}
                >
                  <Card.Meta
                    title={
                      <Space direction="vertical" style={{ width: '100%' }} size={4}>
                        <Text strong style={{ fontSize: 16 }}>
                          {subscription.name}
                        </Text>
                        <div>
                          <Tag color={subscription.enabled ? 'success' : 'default'}>
                            {subscription.enabled ? 'Enabled' : 'Disabled'}
                          </Tag>
                        </div>
                      </Space>
                    }
                    description={
                      <Space direction="vertical" style={{ width: '100%' }} size={8}>
                        {/* Data Sources */}
                        <div>
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            Data Sources:
                          </Text>
                          <div style={{ marginTop: 4 }}>
                            {subscription.sources.arxiv && (
                              <Tag icon={<FileTextOutlined />} color="blue">
                                ArXiv
                              </Tag>
                            )}
                            {subscription.sources.github && (
                              <Tag icon={<GithubOutlined />} color="default">
                                GitHub
                              </Tag>
                            )}
                          </div>
                        </div>

                        {/* Keywords Preview */}
                        <div>
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            Keywords:
                          </Text>
                          <div style={{ marginTop: 4 }}>
                            {getKeywordsPreview(subscription).map((keyword, idx) => (
                              <Tag key={idx} style={{ marginBottom: 4 }}>
                                {keyword}
                              </Tag>
                            ))}
                            {getExtraKeywordsCount(subscription) > 0 && (
                              <Tag>+{getExtraKeywordsCount(subscription)}</Tag>
                            )}
                          </div>
                        </div>

                        {/* Schedule */}
                        <div>
                          <Space size={8}>
                            <Tag icon={<ClockCircleOutlined />} color="purple">
                              {subscription.schedule.frequency}
                            </Tag>
                            <Tag
                              color={
                                subscription.schedule.priority === 'high'
                                  ? 'red'
                                  : subscription.schedule.priority === 'medium'
                                  ? 'orange'
                                  : 'green'
                              }
                            >
                              {subscription.schedule.priority}
                            </Tag>
                          </Space>
                        </div>

                        {/* Created Date */}
                        <div>
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            <CalendarOutlined /> Created: {formatDate(subscription.created_at)}
                          </Text>
                        </div>
                      </Space>
                    }
                  />
                </Card>
              </Col>
            ))}
          </Row>
        )}
      </Content>

      {/* Create/Edit Modal */}
      <Modal
        title={modalMode === 'create' ? 'New Subscription' : 'Edit Subscription'}
        open={modalVisible}
        onCancel={() => setModalVisible(false)}
        footer={null}
        width={800}
        destroyOnClose
      >
        <SubscriptionForm
          initialData={modalMode === 'edit' ? currentSubscription || undefined : undefined}
          onSubmit={handleSubmit}
          onCancel={() => setModalVisible(false)}
        />
      </Modal>
    </Layout>
  );
};
