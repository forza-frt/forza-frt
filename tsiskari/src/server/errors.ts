/** Ожидаемая ошибка с текстом, который можно показать человеку. */
export class UserError extends Error {
  constructor(
    message: string,
    public status = 400,
    public data?: unknown,
  ) {
    super(message);
  }
}
