from rabbitmq import RabbitMQ

import argparse


def callback(ch, method, properties, body):
    print(f"Received {body}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-q", "--queue", help="Queue name to publish to", default="pt.reconfig.in")
    args = parser.parse_args()

    queue = str(args.queue)
    rabbitmq = RabbitMQ()
    rabbitmq.consume(queue, callback)
