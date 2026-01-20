import { Injectable } from '@nestjs/common';
import { MessageRole } from '@maritime/shared';

@Injectable()
export class AppService {
  getHello(): string {
    console.log(MessageRole.USER);
    return 'Hello World!';
  }
}

