/**
 * Subscription Form Component
 * 
 * A comprehensive form for creating and editing subscription configurations.
 * Supports both ArXiv and GitHub data sources with full validation.
 */
import { useEffect } from 'react';
import {
  Form,
  Input,
  Switch,
  Select,
  InputNumber,
  Radio,
  TimePicker,
  Button,
  Tabs,
  Space,
  Alert,
} from 'antd';
import type { FormInstance } from 'antd';
import dayjs from 'dayjs';
import type {
  Subscription,
  CreateSubscriptionRequest,
  UpdateSubscriptionRequest,
} from '../../types/api';

const { Option } = Select;

interface SubscriptionFormProps {
  /** Initial data for editing mode (undefined for create mode) */
  initialData?: Subscription;
  /** Callback when form is submitted successfully */
  onSubmit: (data: CreateSubscriptionRequest | UpdateSubscriptionRequest) => void;
  /** Callback when user cancels the form */
  onCancel: () => void;
}

/**
 * Subscription Form Component
 * 
 * @example
 * // Create mode
 * <SubscriptionForm onSubmit={handleCreate} onCancel={handleCancel} />
 * 
 * // Edit mode
 * <SubscriptionForm 
 *   initialData={subscription} 
 *   onSubmit={handleUpdate} 
 *   onCancel={handleCancel} 
 * />
 */
export const SubscriptionForm: React.FC<SubscriptionFormProps> = ({
  initialData,
  onSubmit,
  onCancel,
}) => {
  const [form] = Form.useForm();
  const isEditMode = !!initialData;

  // Watch frequency to conditionally show time picker
  const frequency = Form.useWatch('frequency', form);

  // Initialize form with data if in edit mode
  useEffect(() => {
    if (initialData) {
      form.setFieldsValue({
        name: initialData.name,
        enabled: initialData.enabled,
        // ArXiv source
        arxiv_keywords: initialData.sources.arxiv?.keywords || [],
        arxiv_max_results: initialData.sources.arxiv?.max_results || 100,
        // GitHub source
        github_topics: initialData.sources.github?.topics || [],
        github_keywords: initialData.sources.github?.keywords || [],
        github_min_stars: initialData.sources.github?.min_stars || 50,
        github_languages: initialData.sources.github?.languages || [],
        // Schedule
        frequency: initialData.schedule.frequency,
        time: initialData.schedule.time ? dayjs(initialData.schedule.time, 'HH:mm') : undefined,
        priority: initialData.schedule.priority,
      });
    } else {
      // Set defaults for create mode
      form.setFieldsValue({
        enabled: true,
        arxiv_max_results: 100,
        github_min_stars: 50,
        frequency: 'daily',
        priority: 'medium',
      });
    }
  }, [initialData, form]);

  /**
   * Custom validator to ensure at least one data source is configured
   */
  const validateDataSources = async (_: any, __: any) => {
    const arxivKeywords = form.getFieldValue('arxiv_keywords') || [];
    const githubTopics = form.getFieldValue('github_topics') || [];
    const githubKeywords = form.getFieldValue('github_keywords') || [];

    const hasArxiv = arxivKeywords.length > 0;
    const hasGithub = githubTopics.length > 0 || githubKeywords.length > 0;

    if (!hasArxiv && !hasGithub) {
      throw new Error('Please configure at least one data source (ArXiv or GitHub)');
    }
  };

  /**
   * Custom validator for GitHub sources
   */
  const validateGithubSource = async (_: any, __: any) => {
    const topics = form.getFieldValue('github_topics') || [];
    const keywords = form.getFieldValue('github_keywords') || [];

    // If any GitHub field is filled, require at least topics or keywords
    const minStars = form.getFieldValue('github_min_stars');
    const languages = form.getFieldValue('github_languages') || [];

    if ((minStars !== undefined && minStars !== 50) || languages.length > 0) {
      if (topics.length === 0 && keywords.length === 0) {
        throw new Error('Please provide at least topics or keywords for GitHub source');
      }
    }
  };

  /**
   * Handle form submission
   */
  const handleFinish = (values: any) => {
    // Build sources configuration
    const sources: any = {};

    // ArXiv source
    if (values.arxiv_keywords && values.arxiv_keywords.length > 0) {
      sources.arxiv = {
        keywords: values.arxiv_keywords,
        max_results: values.arxiv_max_results || 100,
      };
    }

    // GitHub source
    if (
      (values.github_topics && values.github_topics.length > 0) ||
      (values.github_keywords && values.github_keywords.length > 0)
    ) {
      sources.github = {
        topics: values.github_topics || [],
        keywords: values.github_keywords || [],
        min_stars: values.github_min_stars || 50,
        languages: values.github_languages || [],
      };
    }

    // Build schedule configuration
    const schedule = {
      frequency: values.frequency,
      time: values.time ? values.time.format('HH:mm') : undefined,
      priority: values.priority || 'medium',
    };

    // Build final payload
    const payload: CreateSubscriptionRequest | UpdateSubscriptionRequest = {
      name: values.name,
      enabled: values.enabled !== undefined ? values.enabled : true,
      sources,
      schedule,
    };

    onSubmit(payload);
  };

  return (
    <Form
      form={form}
      layout="vertical"
      onFinish={handleFinish}
      autoComplete="off"
    >
      {/* Basic Information */}
      <Form.Item
        name="name"
        label="Subscription Name"
        rules={[
          { required: true, message: 'Please enter subscription name' },
          { min: 1, max: 100, message: 'Name must be between 1 and 100 characters' },
        ]}
      >
        <Input placeholder="e.g., RAG Research" size="large" />
      </Form.Item>

      <Form.Item name="enabled" label="Enabled" valuePropName="checked">
        <Switch checkedChildren="Enabled" unCheckedChildren="Disabled" />
      </Form.Item>

      {/* Data Sources Configuration */}
      <Form.Item
        label="Data Sources"
        required
        help="Configure at least one data source"
      >
        <Tabs
          defaultActiveKey="arxiv"
          items={[
            {
              key: 'arxiv',
              label: '📄 ArXiv',
              children: (
                <Space direction="vertical" style={{ width: '100%' }}>
                  <Form.Item
                    name="arxiv_keywords"
                    label="Keywords"
                    rules={[
                      { validator: validateDataSources },
                    ]}
                  >
                    <Select
                      mode="tags"
                      placeholder="Enter your research keywords and press Enter (e.g., cs.CL, transformer)"
                      size="large"
                      style={{ width: '100%' }}
                    />
                  </Form.Item>

                  <Form.Item
                    name="arxiv_max_results"
                    label="Maximum Results per Crawl"
                  >
                    <InputNumber
                      min={1}
                      max={500}
                      placeholder="100"
                      size="large"
                      style={{ width: '100%' }}
                    />
                  </Form.Item>
                </Space>
              ),
            },
            {
              key: 'github',
              label: '⚙️ GitHub',
              children: (
                <Space direction="vertical" style={{ width: '100%' }}>
                  <Alert
                    message="At least one of Topics or Keywords is required if using GitHub source"
                    type="info"
                    showIcon
                    style={{ marginBottom: 16 }}
                  />

                  <Form.Item
                    name="github_topics"
                    label="Topics"
                    rules={[
                      { validator: validateGithubSource },
                    ]}
                  >
                    <Select
                      mode="tags"
                      placeholder="Enter GitHub topics (e.g., rag, llm)"
                      size="large"
                      style={{ width: '100%' }}
                    />
                  </Form.Item>

                  <Form.Item
                    name="github_keywords"
                    label="Search Keywords"
                  >
                    <Select
                      mode="tags"
                      placeholder="Enter research keywords"
                      size="large"
                      style={{ width: '100%' }}
                    />
                  </Form.Item>

                  <Form.Item
                    name="github_min_stars"
                    label="Minimum Stars"
                  >
                    <InputNumber
                      min={0}
                      max={10000}
                      placeholder="50"
                      size="large"
                      style={{ width: '100%' }}
                    />
                  </Form.Item>

                  <Form.Item
                    name="github_languages"
                    label="Programming Languages"
                  >
                    <Select
                      mode="multiple"
                      placeholder="Select languages"
                      size="large"
                      style={{ width: '100%' }}
                    >
                      <Option value="Python">Python</Option>
                      <Option value="JavaScript">JavaScript</Option>
                      <Option value="TypeScript">TypeScript</Option>
                      <Option value="Go">Go</Option>
                      <Option value="Rust">Rust</Option>
                      <Option value="C++">C++</Option>
                      <Option value="Java">Java</Option>
                    </Select>
                  </Form.Item>
                </Space>
              ),
            },
          ]}
        />
      </Form.Item>

      {/* Schedule Configuration */}
      <Form.Item
        name="frequency"
        label="Update Frequency"
        rules={[{ required: true, message: 'Please select update frequency' }]}
      >
        <Radio.Group size="large">
          <Radio.Button value="hourly">Hourly</Radio.Button>
          <Radio.Button value="daily">Daily</Radio.Button>
          <Radio.Button value="weekly">Weekly</Radio.Button>
        </Radio.Group>
      </Form.Item>

      {(frequency === 'daily' || frequency === 'weekly') && (
        <Form.Item
          name="time"
          label="Execution Time"
          rules={[
            {
              required: true,
              message: 'Please select execution time for daily/weekly frequency',
            },
          ]}
        >
          <TimePicker
            format="HH:mm"
            placeholder="Select time (e.g., 08:00)"
            size="large"
            style={{ width: '100%' }}
          />
        </Form.Item>
      )}

      <Form.Item
        name="priority"
        label="Priority Level"
        rules={[{ required: true, message: 'Please select priority' }]}
      >
        <Select size="large" placeholder="Select priority">
          <Option value="high">🔴 High</Option>
          <Option value="medium">🟡 Medium</Option>
          <Option value="low">🟢 Low</Option>
        </Select>
      </Form.Item>

      {/* Action Buttons */}
      <Form.Item>
        <Space>
          <Button type="primary" htmlType="submit" size="large">
            {isEditMode ? 'Update Subscription' : 'Create Subscription'}
          </Button>
          <Button onClick={onCancel} size="large">
            Cancel
          </Button>
        </Space>
      </Form.Item>
    </Form>
  );
};
