from django.core.mail.backends.console import EmailBackend as ConsoleBackend


class EmailBackend(ConsoleBackend):
    def write_message(self, message):
        self.stream.write(
            '\n===== E-MAIL (desenvolvimento) =====\n'
            f'Para: {", ".join(message.to)}\n'
            f'Assunto: {message.subject}\n\n'
            f'{message.body}\n'
            '====================================\n'
        )
