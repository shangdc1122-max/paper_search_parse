/**
 * Chat-style Paper Search Interface
 */
import { useState, useRef, useEffect } from 'react';
import { Input, Button, Card, Typography, Space, Tag, Spin, Empty, Layout } from 'antd';
import { SendOutlined, RocketOutlined } from '@ant-design/icons';
import { searchPapers } from '../api/papers';

const { Title, Text, Paragraph } = Typography;
const { Header, Content, Footer } = Layout;

interface Message {
  id: string;
  type: 'user' | 'assistant';
  content: string;
  papers?: any[];
  timestamp: Date;
}

export const Home: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: '1',
      type: 'assistant',
      content: '你好！我是 AI 论文助手 🔬 \n\n请告诉我你感兴趣的研究方向或关键词，我会帮你找到最相关的论文。',
      timestamp: new Date(),
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || loading) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      type: 'user',
      content: input,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInput('');
    setLoading(true);

    try {
      // 调用后端搜索
      const results = await searchPapers(input, 5);

      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        type: 'assistant',
        content: `找到 ${results.length} 篇相关论文：`,
        papers: results,
        timestamp: new Date(),
      };

      setMessages((prev) => [...prev, assistantMessage]);
    } catch (error) {
      console.error('Search error:', error);
      const errorMessage: Message = {
        id: (Date.now() + 1).toString(),
        type: 'assistant',
        content: '抱歉，搜索出错了。请稍后再试。',
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <Layout style={{ height: '100vh', display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <Header
        style={{
          background: 'white',
          padding: '0 24px',
          boxShadow: '0 2px 8px rgba(0,0,0,0.05)',
          display: 'flex',
          alignItems: 'center',
          gap: '16px',
        }}
      >
        <RocketOutlined style={{ fontSize: 24, color: '#1890ff' }} />
        <Title level={3} style={{ margin: 0 }}>
          Real-Time Paper Reviewer
        </Title>
      </Header>

      {/* Messages Area */}
      <Content
        style={{
          flex: 1,
          overflowY: 'auto',
          padding: '24px',
          background: 'linear-gradient(to bottom, #f0f2f5, #ffffff)',
          display: 'flex',
          flexDirection: 'column',
          gap: '16px',
        }}
      >
        {messages.map((message) => (
          <div
            key={message.id}
            style={{
              display: 'flex',
              justifyContent: message.type === 'user' ? 'flex-end' : 'flex-start',
            }}
          >
            <div style={{ maxWidth: '80%' }}>
              {message.type === 'user' ? (
                <div
                  style={{
                    background: '#1890ff',
                    color: 'white',
                    padding: '12px 16px',
                    borderRadius: '12px',
                    borderBottomRightRadius: '4px',
                  }}
                >
                  <Text style={{ color: 'white', whiteSpace: 'pre-wrap' }}>
                    {message.content}
                  </Text>
                </div>
              ) : (
                <Card
                  style={{
                    borderRadius: '12px',
                    borderBottomLeftRadius: '4px',
                    boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
                  }}
                  bodyStyle={{ padding: '16px' }}
                >
                  <div style={{ marginBottom: message.papers ? 16 : 0 }}>
                    <Text style={{ whiteSpace: 'pre-wrap' }}>{message.content}</Text>
                  </div>

                  {message.papers && message.papers.length > 0 && (
                    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                      {message.papers.map((paper, index) => (
                        <Card
                          key={index}
                          size="small"
                          style={{
                            background: '#fafafa',
                            border: '1px solid #e8e8e8',
                          }}
                        >
                          <Space direction="vertical" size="small" style={{ width: '100%' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px' }}>
                              <Text strong style={{ fontSize: 16, flex: 1 }}>
                                {index + 1}. {paper.title || 'N/A'}
                              </Text>
                              {paper.published_date && (
                                <Text type="secondary" style={{ fontSize: 12, whiteSpace: 'nowrap' }}>
                                  📅 {paper.published_date.substring(0, 7).replace('-', '年') + '月'}
                                </Text>
                              )}
                            </div>

                            <Text type="secondary" style={{ fontSize: 13 }}>
                              {paper.authors?.slice(0, 3).join(', ')}
                              {paper.authors?.length > 3 && ' et al.'}
                            </Text>

                            {paper.abstract && (
                              <Paragraph
                                ellipsis={{ rows: 3, expandable: true, symbol: '展开' }}
                                style={{ margin: '8px 0', fontSize: 14 }}
                              >
                                {paper.abstract}
                              </Paragraph>
                            )}

                            <div>
                              {paper.score && (
                                <Tag color="green">
                                  相关度: {(paper.score * 100).toFixed(1)}%
                                </Tag>
                              )}
                              {paper.categories?.slice(0, 3).map((cat: string) => (
                                <Tag key={cat} color="blue" style={{ marginBottom: 4 }}>
                                  {cat}
                                </Tag>
                              ))}
                            </div>

                            {paper.pdf_url && (
                              <a
                                href={paper.pdf_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                style={{ fontSize: 13 }}
                              >
                                📄 查看 PDF
                              </a>
                            )}
                          </Space>
                        </Card>
                      ))}
                    </Space>
                  )}

                  {message.papers && message.papers.length === 0 && (
                    <Empty
                      description="未找到相关论文，请尝试其他关键词"
                      image={Empty.PRESENTED_IMAGE_SIMPLE}
                    />
                  )}
                </Card>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div style={{ display: 'flex', justifyContent: 'flex-start' }}>
            <Card
              style={{
                borderRadius: '12px',
                borderBottomLeftRadius: '4px',
              }}
              bodyStyle={{ padding: '16px' }}
            >
              <Space>
                <Spin size="small" />
                <Text type="secondary">正在搜索论文...</Text>
              </Space>
            </Card>
          </div>
        )}

        <div ref={messagesEndRef} />
      </Content>

      {/* Input Area */}
      <Footer
        style={{
          padding: '16px 24px',
          background: 'white',
          borderTop: '1px solid #e8e8e8',
          boxShadow: '0 -2px 8px rgba(0,0,0,0.05)',
        }}
      >
        <div style={{ maxWidth: '900px', margin: '0 auto' }}>
          <Space.Compact style={{ width: '100%', marginBottom: '12px' }}>
            <Input
              size="large"
              placeholder="输入研究方向或关键词，如：transformer、深度学习、NLP..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={handleKeyPress}
              disabled={loading}
              style={{ fontSize: 16 }}
            />
            <Button
              type="primary"
              size="large"
              icon={<SendOutlined />}
              onClick={handleSend}
              loading={loading}
            >
              发送
            </Button>
          </Space.Compact>

          <div style={{ textAlign: 'center' }}>
            <Space size="small" wrap>
              <Text type="secondary" style={{ fontSize: 12 }}>
                示例：
              </Text>
              {['transformer', 'deep learning', 'computer vision', 'NLP', 'reinforcement learning'].map(
                (example) => (
                  <Tag
                    key={example}
                    style={{ cursor: 'pointer', marginBottom: 4 }}
                    onClick={() => setInput(example)}
                  >
                    {example}
                  </Tag>
                )
              )}
            </Space>
          </div>
        </div>
      </Footer>
    </Layout>
  );
};
