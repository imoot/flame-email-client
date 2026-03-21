export interface EmailAddress {
  name: string;
  email: string;
}

export interface Attachment {
  id: string;
  filename: string;
  size: number;
  content_type: string;
}

export interface Message {
  id: string;
  subject: string;
  from: EmailAddress[];
  to: EmailAddress[];
  cc: EmailAddress[];
  bcc: EmailAddress[];
  date: string;
  body: string;
  attachments: Attachment[];
}

export interface Draft {
  to: string;
  cc: string;
  bcc: string;
  subject: string;
  body: string;
}

export type SendPayload = {
  to: string;
  cc?: string;
  bcc?: string;
  subject: string;
  body: string;
  confirm_id: string;
};

export type DeletePayload = {
  message_id: string;
  subject: string;
  confirm_id: string;
};

export type DialogState =
  | { type: 'send'; payload: SendPayload }
  | { type: 'delete'; payload: DeletePayload };
