import json
import logging
import ssl as ssl_package

import pika

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

ENCODING_FORMAT = "ascii"

def encode_json(_obj):
    return json.dumps(_obj).encode(ENCODING_FORMAT)


def decode_json(_bytes):
    return json.loads(_bytes.decode(ENCODING_FORMAT))

# RabbitMQ connector class
class RabbitMQ:

    def __init__(self, ip, port, username, password, vhost, exchange_name,
        exchange_type, ssl=None):
        self.logger = logging.getLogger("RabbitMQ")
        self.vhost = vhost
        self.exchange_name = exchange_name
        self.exchange_type = exchange_type

        credentials = pika.PlainCredentials(username, password)
        ssl_options = ssl
        if ssl is not None:
            ssl_context = ssl_package.SSLContext(
                getattr(ssl_package, ssl["protocol"]))
            ssl_context.set_ciphers(ssl["ciphers"])
            ssl_options = pika.SSLOptions(context=ssl_context)

        self.parameters = pika.ConnectionParameters(ip, port, vhost,
                                                    credentials,
                                                    ssl_options=ssl_options)
        self.connection = None
        self.channel = None
        self.queue_name = []

    def __del__(self):
        self.logger.debug("Deleting queues, close channel and connection")
        if self.channel is not None:
            if not self.channel.is_closed and not self.connection.is_closed:
                self.close()
        self.logger.debug("Connection closed.")

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        self.logger.debug("Connection closed.")

    def __enter__(self):
        self.connect_to_server()
        return self

    def connect_to_server(self):
        self.connection = pika.BlockingConnection(self.parameters)
        self.logger.debug("Connected.")
        self.channel = self.connection.channel()
        self.channel.exchange_declare(exchange=self.exchange_name,
                                      exchange_type=self.exchange_type)

    def send_message(self, routing_key, message, properties=None):
        self.channel.basic_publish(exchange=self.exchange_name,
                                   routing_key=routing_key,
                                   body=encode_json(message),
                                   properties=properties)
        self.logger.debug(f"Message sent to {routing_key}.")
        self.logger.debug(message)

    def get_message(self, queue_name):
        (method, properties, body) = self.channel.basic_get(queue=queue_name,
                                                            auto_ack=False)

        self.logger.debug(f"Received message is {body} {method} {properties}")
        if body is not None:
            return decode_json(body)
        else:
            return None

    def declare_local_queue(self, routing_key, queue_name=""):
        # Creates a local queue. Rabbitmq server will clean it if the connection drops.
        result = self.channel.queue_declare(queue=queue_name, durable=True)
        self.logger.info(f"Declared queue result is {result}.")
        created_queue_name = result.method.queue
        self.channel.queue_bind(exchange=self.exchange_name,
                                queue=created_queue_name,
                                routing_key=routing_key)
        self.queue_name.append(created_queue_name)
        self.logger.info(f"Bound {routing_key} --> {created_queue_name}")

        return created_queue_name

    def queues_delete(self):
        self.queue_name = list(set(self.queue_name))
        for name in self.queue_name:
            self.logger.debug(f"Deleting queue:{name}")
            self.channel.queue_unbind(queue=name, exchange=self.exchange_name)
            self.channel.queue_delete(queue=name)

    def close(self):
        self.logger.debug("Deleting created queues by Rabbitmq class")
        self.queues_delete()
        self.logger.debug("Closing channel in rabbitmq")
        self.channel.close()
        self.logger.debug("Closing connection in rabbitmq")
        self.connection.close()

    def subscribe(self, routing_key, on_message_callback, queue_name=""):
        created_queue_name = self.declare_local_queue(routing_key=routing_key, queue_name=queue_name)

        # Register an intermediate function to decode the msg.
        def decode_msg(ch, method, properties, body):
            body_json = decode_json(body)
            on_message_callback(ch, method, properties, body_json)

        self.channel.basic_consume(queue=created_queue_name,
                                   on_message_callback=decode_msg,
                                   auto_ack=True)

        self.logger.info(f"Subscribed to {routing_key} --> {created_queue_name}")
        return created_queue_name

    def start_consuming(self):
        self.channel.start_consuming()

# Simple demonstrating telemetry ingestion and transformation
class RabbitMQClient:

    def __init__(self, logger, rabbit_config: dict):
        self.logger = logger
        self.rabbitmq = RabbitMQ(**rabbit_config)  # Setup RabbitMQ connection

    def setup(self, routing_key: str, queue_name: str):
        self.logger.debug("Connecting to RabbitMQ Server ...")
        self.rabbitmq.connect_to_server()
        self.rabbitmq.subscribe(routing_key=routing_key,
                                on_message_callback=self.data_in,
                                queue_name=queue_name)

    def start(self):
        self.rabbitmq.start_consuming()

    def stop(self):
        self.rabbitmq.close()

    def data_in(self, channel, method, properties, data):
        # To be implemented in subclass
        pass


class RabbitMQProducer:

    def __init__(self, configs: dict):
        assert configs, "Configurations must be provided"
        self.cfgs = configs
        self.rabbitmq_client = RabbitMQ(**self.cfgs)
        self.rabbitmq_client.connect_to_server()

    def send_message(self, queue_name: str, message: dict | list):
        self.rabbitmq_client.send_message(queue_name, message)

    def close(self):
        self.rabbitmq_client.close()
