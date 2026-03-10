/**
 * Paper Card Component
 */
import { Card, Tag, Typography, Progress, Space, Button } from 'antd';
import { FileTextOutlined, TeamOutlined, CalendarOutlined } from '@ant-design/icons';
import type { Paper } from '../../types/api';

const { Title, Text, Paragraph } = Typography;

interface PaperCardProps {
  paper: Paper;
}

export const PaperCard: React.FC<PaperCardProps> = ({ paper }) => {
  const similarityPercent = Math.round(paper.similarity_score * 100);

  return (
    <Card
      hoverable
      style={{ marginBottom: 16 }}
      actions={[
        <Button
          type="link"
          icon={<FileTextOutlined />}
          href={paper.pdf_link}
          target="_blank"
          rel="noopener noreferrer"
        >
          Read PDF
        </Button>,
      ]}
    >
      <Space direction="vertical" size="small" style={{ width: '100%' }}>
        {/* Rank & Title */}
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
          <Tag color="blue" style={{ marginTop: 4 }}>
            #{paper.recommendation_rank}
          </Tag>
          <Title level={5} style={{ margin: 0, flex: 1 }}>
            {paper.title}
          </Title>
        </div>

        {/* Metadata */}
        <Space wrap>
          <Text type="secondary">
            <TeamOutlined /> {paper.authors.slice(0, 3).join(', ')}
            {paper.authors.length > 3 && ' et al.'}
          </Text>
          <Text type="secondary">
            <CalendarOutlined /> {paper.published_date}
          </Text>
        </Space>

        {/* Similarity Score */}
        <div>
          <Text strong>Similarity Score: {similarityPercent}%</Text>
          <Progress
            percent={similarityPercent}
            strokeColor={{
              '0%': '#108ee9',
              '100%': '#87d068',
            }}
            showInfo={false}
          />
        </div>

        {/* Abstract */}
        <Paragraph
          ellipsis={{
            rows: 3,
            expandable: true,
            symbol: 'more',
          }}
          style={{ marginBottom: 0 }}
        >
          {paper.abstract}
        </Paragraph>
      </Space>
    </Card>
  );
};
