from rabbitmq import RabbitMQ

import argparse

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-q", "--queue", help="Queue name to publish to", default="pt.reconfig.in")
    parser.add_argument("-m", "--message", help="Message to be publish", default="Post this message to RabbitMQ!")
    args = parser.parse_args()

    rabbitmq = RabbitMQ()
    message = str(args.message)
    queue = str(args.queue)
    rabbitmq.publish(queue, message)
    print(f"Sent message: {message} to queue: {queue}")
    rabbitmq.close()
